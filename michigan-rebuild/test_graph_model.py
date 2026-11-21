"""Tests for the isolated graph model primitives and fit/predict contract."""

import unittest

import torch

from graph_model import _Ranker, fit_predict, shuffled_edges


class GraphModelTests(unittest.TestCase):
    def test_messages_follow_source_to_target_direction(self):
        model = _Ranker(1, "graph")
        with torch.no_grad():
            for parameter in model.parameters():
                parameter.zero_()
            model.encoder.weight[0, 0] = 1.0
            model.relation_messages[0].weight[0, 0] = 1.0
            model.update.weight[0, 16] = 1.0  # aggregated message enters state
            model.output.weight[0, 0] = 1.0
        features = torch.tensor([[1.0], [0.0]])
        forward_edge = torch.tensor([[0], [1], [0]])
        reverse_edge = torch.tensor([[1], [0], [0]])
        forward_scores = model(features, forward_edge)
        reverse_scores = model(features, reverse_edge)
        self.assertGreater(float(forward_scores[1].detach()), float(reverse_scores[1].detach()))

    def test_actual_and_zero_message_graphs_can_score_differently(self):
        torch.manual_seed(7)
        model = _Ranker(2, "graph")
        features = torch.tensor([[1.0, 0.0], [0.0, 1.0], [0.2, 0.2]])
        actual = torch.tensor([[0, 1], [2, 2], [0, 1]])
        no_edges = torch.empty((3, 0), dtype=torch.long)
        self.assertFalse(torch.allclose(model(features, actual), model(features, no_edges)))

    def test_no_edge_graph_is_flat_path(self):
        graph = _Ranker(2, "graph")
        flat = _Ranker(2, "flat")
        flat.load_state_dict(graph.state_dict())
        features = torch.tensor([[1.0, 0.0], [0.0, 1.0]])
        no_edges = torch.empty((3, 0), dtype=torch.long)
        self.assertTrue(torch.equal(graph(features, no_edges), flat(features, no_edges)))

    def test_fit_predict_is_deterministic_and_keeps_graphs_separate(self):
        train = [{
            "features": [[1.0, 0.0], [0.0, 1.0], [0.8, 0.2], [0.1, 0.9]],
            "edges": [(0, 2, 0), (1, 3, 1)],
            "labels": [1, 0, 1, 0],
            "ids": ["a", "b", "c", "d"],
        }]
        inference = [
            {"features": [[0.9, 0.1], [0.1, 0.9]], "edges": [(0, 1, 0)]},
            {"features": [[0.7, 0.3], [0.2, 0.8]], "edges": []},
        ]
        first = fit_predict(train, inference, "graph", seed=9, epochs=12)
        second = fit_predict(train, inference, "graph", seed=9, epochs=12)
        self.assertEqual(first, second)
        self.assertEqual([len(scores) for scores in first], [2, 2])
        self.assertTrue(all(0.0 <= score <= 1.0 for group in first for score in group))

    def test_training_excludes_unknown_labels_and_inference_rejects_labels(self):
        train = [{
            "features": [[1.0], [0.0], [0.5]],
            "edges": [],
            "labels": [1, 0, None],
        }]
        scores = fit_predict(train, [{"features": [[0.2]], "edges": []}], "flat", epochs=3)
        self.assertEqual(len(scores[0]), 1)
        with self.assertRaisesRegex(ValueError, "must not contain labels"):
            fit_predict(train, [{"features": [[0.2]], "edges": [], "labels": [0]}], "flat", epochs=3)

    def test_shuffled_graph_is_deterministic_and_null_modes_accept_no_edges(self):
        train = [{"features": [[1.0], [0.0], [0.4]],
                  "edges": [(0, 1, 0), (2, 1, 0)], "labels": [1, 0, 1]}]
        inference = [{"features": [[1.0], [0.2], [0.0]], "edges": []}]
        for mode in ("shuffled", "zero"):
            one = fit_predict(train, inference, mode, seed=3, epochs=4)
            two = fit_predict(train, inference, mode, seed=3, epochs=4)
            self.assertEqual(one, two)
            self.assertEqual(len(one[0]), 3)

    def test_shuffled_edges_preserve_relation_and_report_swaps(self):
        edges = torch.tensor([[0, 2], [1, 3], [0, 0]], dtype=torch.long)
        shuffled, telemetry = shuffled_edges(edges, num_nodes=4, seed=1)
        self.assertEqual(shuffled.shape, edges.shape)
        self.assertEqual(sorted(shuffled[2].tolist()), [0, 0])
        self.assertEqual(telemetry["swaps"], 1)
        self.assertEqual(telemetry["feasible_pairs"], 1)
        self.assertFalse(telemetry["zero_feasible"])
        self.assertFalse(torch.equal(shuffled, edges))
        self.assertTrue(all(int(source) != int(target) for source, target in zip(shuffled[0], shuffled[1])))

    def test_shuffled_edges_reports_no_feasible_swap_and_rejects_duplicates(self):
        complete_two_node_graph = torch.tensor([[0, 1], [1, 0], [0, 0]], dtype=torch.long)
        unchanged, telemetry = shuffled_edges(complete_two_node_graph, num_nodes=2, seed=4)
        self.assertTrue(torch.equal(unchanged, complete_two_node_graph))
        self.assertTrue(telemetry["zero_feasible"])
        self.assertEqual(telemetry["swaps"], 0)
        duplicated = torch.tensor([[0, 0], [1, 1], [0, 0]], dtype=torch.long)
        with self.assertRaisesRegex(ValueError, "duplicate typed edges"):
            shuffled_edges(duplicated, num_nodes=2, seed=4)
        # Relation IDs are independent of node indices, including tiny graphs.
        two_nodes = torch.tensor([[0], [1], [3]], dtype=torch.long)
        _, tiny_graph_telemetry = shuffled_edges(two_nodes, num_nodes=2, seed=4)
        self.assertEqual(tiny_graph_telemetry["input_edges"], 1)


if __name__ == "__main__":
    unittest.main()
