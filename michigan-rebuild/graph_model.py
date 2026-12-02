"""Small CPU baselines for cutoff-isolated project-graph ranking.

Input batches are point-in-time snapshots prepared by the caller. This module
validates tensor shape and edge mechanics; it cannot establish source dates,
identity adjudication, or forecast validity.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from hashlib import sha256
from pathlib import Path
from typing import Any

import torch
from torch import nn
from torch.nn import functional as F

RELATION_COUNT = 4
HIDDEN_DIM = 16


def _validate_batch(batch: dict[str, Any], *, training: bool, index: int) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor | None]:
    if not isinstance(batch, dict):
        raise TypeError(f"batch {index} must be a dict")
    if "features" not in batch:
        raise ValueError(f"batch {index} is missing features")
    features = torch.as_tensor(batch["features"], dtype=torch.float32, device="cpu")
    if features.ndim != 2 or features.shape[0] == 0 or features.shape[1] == 0:
        raise ValueError(f"batch {index} features must be a non-empty N x F matrix")
    if not torch.isfinite(features).all():
        raise ValueError(f"batch {index} features must be finite")

    raw_edges = batch.get("edges", [])
    try:
        edge_rows = list(raw_edges)
    except TypeError as exc:
        raise ValueError(f"batch {index} edges must be iterable triples") from exc
    edge_values: list[tuple[int, int, int]] = []
    seen_edges: set[tuple[int, int, int]] = set()
    for edge in edge_rows:
        if not isinstance(edge, (list, tuple)) or len(edge) != 3:
            raise ValueError(f"batch {index} edges must be (source, target, relation_id) triples")
        source, target, relation = edge
        if any(isinstance(value, bool) or not isinstance(value, int) for value in edge):
            raise ValueError(f"batch {index} edge indices and relation ids must be integers")
        if not (0 <= source < features.shape[0] and 0 <= target < features.shape[0]):
            raise ValueError(f"batch {index} edge endpoint is outside its graph")
        if source == target:
            raise ValueError(f"batch {index} self-edges are not allowed")
        if not 0 <= relation < RELATION_COUNT:
            raise ValueError(f"batch {index} relation id must be in [0, {RELATION_COUNT - 1}]")
        edge_value = (source, target, relation)
        if edge_value in seen_edges:
            raise ValueError(f"batch {index} duplicate typed edges are not allowed")
        seen_edges.add(edge_value)
        edge_values.append(edge_value)
    if edge_values:
        edges = torch.tensor(edge_values, dtype=torch.long, device="cpu").T.contiguous()
    else:
        edges = torch.empty((3, 0), dtype=torch.long, device="cpu")

    if training:
        labels_raw = batch.get("labels")
        if labels_raw is None or len(labels_raw) != features.shape[0]:
            raise ValueError(f"training batch {index} needs one label per feature row")
        labels: list[float] = []
        for label in labels_raw:
            if label is None:
                labels.append(float("nan"))
            elif label in (0, 1) and not isinstance(label, bool):
                labels.append(float(label))
            else:
                raise ValueError(f"training batch {index} labels must be 0, 1, or None")
        target_tensor = torch.tensor(labels, dtype=torch.float32, device="cpu")
    else:
        if "labels" in batch:
            raise ValueError(f"inference batch {index} must not contain labels")
        target_tensor = None

    ids = batch.get("ids")
    if ids is not None and (not isinstance(ids, Sequence) or len(ids) != features.shape[0]):
        raise ValueError(f"batch {index} ids must have one stable ID per feature row")
    return features, edges, target_tensor


class _Ranker(nn.Module):
    """Flat MLP or directed, relation-specific one-hop message-passing ranker."""

    def __init__(self, input_dim: int, mode: str):
        super().__init__()
        self.mode = mode
        self.encoder = nn.Linear(input_dim, HIDDEN_DIM)
        self.relation_messages = nn.ModuleList(
            nn.Linear(HIDDEN_DIM, HIDDEN_DIM, bias=False) for _ in range(RELATION_COUNT)
        )
        self.relation_bias = nn.Embedding(RELATION_COUNT, HIDDEN_DIM)
        self.update = nn.Linear(HIDDEN_DIM * 2, HIDDEN_DIM)
        self.output = nn.Linear(HIDDEN_DIM, 1)

    def forward(self, features: torch.Tensor, edges: torch.Tensor) -> torch.Tensor:
        encoded = torch.tanh(self.encoder(features))
        if self.mode in {"flat", "zero"} or edges.shape[1] == 0:
            state = encoded
        else:
            sources, targets, relations = edges
            messages = torch.stack([
                self.relation_messages[int(relation)](encoded[int(source)])
                + self.relation_bias.weight[int(relation)]
                for source, relation in zip(sources.tolist(), relations.tolist(), strict=True)
            ])
            aggregate = torch.zeros_like(encoded)
            aggregate.index_add_(0, targets, messages)
            degree = torch.zeros((features.shape[0], 1), dtype=features.dtype, device=features.device)
            degree.index_add_(0, targets, torch.ones((targets.numel(), 1), dtype=features.dtype))
            aggregate = aggregate / degree.clamp_min(1.0)
            updated = torch.tanh(self.update(torch.cat((encoded, aggregate), dim=1)))
            state = torch.where(degree > 0, updated, encoded)
        return self.output(state).squeeze(-1)


def shuffled_edges(edges: torch.Tensor, *, num_nodes: int, seed: int) -> tuple[torch.Tensor, dict[str, int | bool]]:
    """Degree-preserving directed double-edge swaps within relation types.

    Returns shuffled edges and audit telemetry. Each accepted swap preserves
    source/target degree and relation counts while rejecting self-loops,
    duplicate typed edges, and no-op swaps. A graph with no feasible swap is
    returned unchanged and explicitly reported.
    """
    if edges.ndim != 2 or edges.shape[0] != 3:
        raise ValueError("edges must be a 3 x E tensor")
    if edges.dtype not in (torch.int8, torch.int16, torch.int32, torch.int64, torch.uint8):
        raise ValueError("edges must use an integer tensor dtype")
    if num_nodes < 0:
        raise ValueError("num_nodes must be non-negative")
    if edges.numel():
        endpoints = edges[:2]
        relations = edges[2]
        if int(endpoints.min()) < 0 or int(endpoints.max()) >= num_nodes:
            raise ValueError("edge endpoint outside valid range")
        if int(relations.min()) < 0 or int(relations.max()) >= RELATION_COUNT:
            raise ValueError(f"relation id must be in [0, {RELATION_COUNT - 1}]")
    edge_list = [tuple(int(value) for value in row) for row in edges.T.tolist()]
    if any(source == target for source, target, _ in edge_list):
        raise ValueError("self-edges are not allowed")
    if len(edge_list) != len(set(edge_list)):
        raise ValueError("duplicate typed edges are not allowed")
    if any(not 0 <= relation < RELATION_COUNT for _, _, relation in edge_list):
        raise ValueError(f"relation id must be in [0, {RELATION_COUNT - 1}]")

    rng = random.Random(seed)
    groups: dict[int, list[int]] = {}
    for index, (_, _, relation) in enumerate(edge_list):
        groups.setdefault(relation, []).append(index)
    possible_pairs = sum(len(group) * (len(group) - 1) // 2 for group in groups.values())
    feasible_pairs = 0
    for group in groups.values():
        for offset, left in enumerate(group):
            source_a, target_a, relation = edge_list[left]
            for right in group[offset + 1:]:
                source_b, target_b, _ = edge_list[right]
                proposed_a = (source_a, target_b, relation)
                proposed_b = (source_b, target_a, relation)
                remaining = set(edge_list)
                remaining.remove(edge_list[left])
                remaining.remove(edge_list[right])
                if (proposed_a != edge_list[left] or proposed_b != edge_list[right]) and \
                        proposed_a[0] != proposed_a[1] and proposed_b[0] != proposed_b[1] and \
                        proposed_a not in remaining and proposed_b not in remaining and proposed_a != proposed_b:
                    feasible_pairs += 1
    attempt_budget = max(1, possible_pairs)
    attempts = 0
    swaps = 0
    current = list(edge_list)
    pending_pairs = [
        (left, right)
        for group in groups.values()
        for position, left in enumerate(group)
        for right in group[position + 1:]
    ]
    rng.shuffle(pending_pairs)
    for left, right in pending_pairs[:attempt_budget]:
        attempts += 1
        source_a, target_a, relation = current[left]
        source_b, target_b, relation_b = current[right]
        proposed_a = (source_a, target_b, relation)
        proposed_b = (source_b, target_a, relation_b)
        if proposed_a == current[left] and proposed_b == current[right]:
            continue
        if proposed_a[0] == proposed_a[1] or proposed_b[0] == proposed_b[1]:
            continue
        remaining = set(current)
        remaining.remove(current[left])
        remaining.remove(current[right])
        if proposed_a in remaining or proposed_b in remaining or proposed_a == proposed_b:
            continue
        current[left], current[right] = proposed_a, proposed_b
        swaps += 1

    result = torch.tensor(current, dtype=torch.long, device=edges.device).T.contiguous() if current else edges.clone()
    return result, {
        "input_edges": len(edge_list),
        "relation_groups": len(groups),
        "candidate_pairs": possible_pairs,
        "feasible_pairs": feasible_pairs,
        "attempts": attempts,
        "swaps": swaps,
        "changed_edges": swaps * 2,
        "zero_feasible": feasible_pairs == 0,
        "zero_swaps": swaps == 0,
        "seed": seed,
    }


def _mode_edges(edges: torch.Tensor, mode: str, rng: random.Random, num_nodes: int) -> torch.Tensor:
    if mode != "shuffled":
        return edges
    result, _telemetry = shuffled_edges(edges, num_nodes=num_nodes, seed=rng.randrange(2**32))
    return result


def fit_predict(
    train_batches: list[dict[str, Any]],
    inference_batches: list[dict[str, Any]],
    mode: str,
    *,
    seed: int = 41,
    epochs: int = 80,
    fold_weighting: bool = False,
    receipt: dict | None = None,
    checkpoint: Path | None = None,
) -> list[list[float]]:
    """Fit on observed train labels and return one aligned score list per graph.

    Modes: ``flat`` ignores all edges; ``graph`` uses source→target typed
    messages; ``shuffled`` uses relation-constrained degree-preserving swaps inside each graph; ``zero``
    uses the same raw node features with messages suppressed. Inference batches
    must omit ``labels`` entirely. Higher scores indicate greater model rank,
    not calibrated probabilities.
    """
    if mode not in {"flat", "graph", "shuffled", "zero"}:
        raise ValueError("mode must be flat, graph, shuffled, or zero")
    if not train_batches:
        raise ValueError("at least one training batch is required")
    if epochs <= 0:
        raise ValueError("epochs must be positive")
    parsed_train = [_validate_batch(batch, training=True, index=i) for i, batch in enumerate(train_batches)]
    parsed_inference = [_validate_batch(batch, training=False, index=i) for i, batch in enumerate(inference_batches)]
    input_dim = parsed_train[0][0].shape[1]
    if any(features.shape[1] != input_dim for features, _, _ in parsed_train + parsed_inference):
        raise ValueError("all batches must use the same feature dimension")
    observed_count = sum(int(torch.isfinite(labels).sum()) for _, _, labels in parsed_train if labels is not None)
    if observed_count == 0:
        raise ValueError("training batches contain no observed labels")
    fold_positives = sum(int((labels == 1).sum()) for _, _, labels in parsed_train if labels is not None)
    fold_negatives = observed_count - fold_positives
    fold_weight = fold_negatives / fold_positives if fold_negatives and fold_positives else 1.0

    # Keep CPU execution deterministic and avoid changing the caller's RNG/thread settings.
    previous_threads = torch.get_num_threads()
    previous_rng = torch.random.get_rng_state()
    torch.set_num_threads(1)
    try:
        torch.manual_seed(seed)
        model = _Ranker(input_dim, mode).cpu()
        optimizer = torch.optim.AdamW(model.parameters(), lr=0.01, weight_decay=0.02)
        edge_rng = random.Random(seed ^ 0x5EED)
        train_edges = [
            _mode_edges(edges, mode, edge_rng, features.shape[0])
            for features, edges, _ in parsed_train
        ]
        for _ in range(epochs):
            optimizer.zero_grad()
            losses = []
            for (features, _, labels), edges in zip(parsed_train, train_edges, strict=True):
                assert labels is not None
                mask = torch.isfinite(labels)
                if not mask.any():
                    continue
                logits = model(features, edges)
                observed = labels[mask]
                positives = float((observed == 1).sum())
                negatives = float((observed == 0).sum())
                pos_weight = torch.tensor(fold_weight if fold_weighting else negatives / positives if positives else 1.0)
                losses.append(F.binary_cross_entropy_with_logits(
                    logits[mask], observed, pos_weight=pos_weight
                ))
            loss = torch.stack(losses).mean()
            loss.backward()
            optimizer.step()

        model.eval()
        if receipt is not None:
            weights = sha256()
            for name, tensor in sorted(model.state_dict().items()):
                weights.update(name.encode("utf-8"))
                weights.update(tensor.detach().contiguous().numpy().tobytes())
            receipt.update(weights_sha256=weights.hexdigest(), seed=seed, mode=mode, epochs=epochs,
                           fold_positives=fold_positives, fold_negatives=fold_negatives,
                           positive_weight=fold_weight if fold_weighting else None)
        if checkpoint is not None:
            torch.save({"state": model.state_dict(), "input_dim": input_dim, "mode": mode, "seed": seed}, checkpoint)
        predictions: list[list[float]] = []
        inference_rng = random.Random(seed ^ 0x5EED)
        with torch.no_grad():
            for features, edges, _ in parsed_inference:
                edges = _mode_edges(edges, mode, inference_rng, features.shape[0])
                predictions.append(torch.sigmoid(model(features, edges)).tolist())
        return predictions
    finally:
        torch.random.set_rng_state(previous_rng)
        torch.set_num_threads(previous_threads)


def predict_checkpoint(path: Path, batch: dict) -> list[float]:
    """Reproduce one research inference from locally saved tensor weights."""
    saved = torch.load(path, map_location="cpu", weights_only=True)
    features, edges, _ = _validate_batch(batch, training=False, index=0)
    model = _Ranker(saved["input_dim"], saved["mode"]).cpu()
    model.load_state_dict(saved["state"])
    model.eval()
    edges = _mode_edges(edges, saved["mode"], random.Random(saved["seed"] ^ 0x5EED), features.shape[0])
    with torch.no_grad():
        return torch.sigmoid(model(features, edges)).tolist()


__all__ = ["fit_predict", "predict_checkpoint"]
