"""CLI for training and fine-tuning RootCauseGAT on synthetic or recorded episodes."""

from __future__ import annotations

import argparse
import os
import random
from pathlib import Path

import torch

from arcae.eval.benchmark import FAULT_TYPES, SERVICES, simulate_episode
from arcae.rca.dataset import graph_to_pyg
from arcae.rca.gnn_model import RootCauseGAT, rank_gnn


def train_and_save(
    episodes_count: int = 30,
    epochs: int = 40,
    lr: float = 1e-2,
    resume_path: Path | None = None,
    output_path: Path = Path("data/gatv2.pt"),
    seed: int = 42,
) -> dict[str, object]:
    """Train or fine-tune RootCauseGAT and save its state_dict checkpoint."""
    rng = random.Random(seed)
    episodes = [
        simulate_episode(rng.choice(SERVICES), rng.choice(FAULT_TYPES), seed=seed + i)
        for i in range(episodes_count)
    ]

    model = RootCauseGAT()
    if resume_path and resume_path.exists():
        model.load_state_dict(torch.load(resume_path, weights_only=True))

    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)
    pyg_items = [graph_to_pyg(g, target)[0] for g, target in episodes]
    pyg_items = [d for d in pyg_items if d.y is not None]

    model.train()
    last_loss = 0.0
    for _ in range(epochs):
        total_loss = 0.0
        for data in pyg_items:
            opt.zero_grad()
            logits = model(data)
            loss = torch.nn.functional.cross_entropy(logits.unsqueeze(0), data.y)
            loss.backward()
            opt.step()
            total_loss += float(loss.item())
        last_loss = total_loss / max(1, len(pyg_items))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), output_path)

    # Quick sanity eval on 10 held-out episodes
    hits_at_1 = 0
    for i in range(10):
        g, truth = simulate_episode(rng.choice(SERVICES), rng.choice(FAULT_TYPES), seed=seed + 1000 + i)
        ranked = rank_gnn(g, model)
        if ranked and ranked[0][0] == truth:
            hits_at_1 += 1

    return {
        "checkpoint": str(output_path),
        "resumed_from": str(resume_path) if resume_path else None,
        "episodes": len(pyg_items),
        "epochs": epochs,
        "final_loss": round(last_loss, 4),
        "val_ac1": hits_at_1 / 10.0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train or fine-tune ARCAE GATv2 model")
    parser.add_argument("--episodes", type=int, default=30)
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--lr", type=float, default=1e-2)
    parser.add_argument("--resume", type=Path, default=None, help="Existing checkpoint to fine-tune")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(os.getenv("ARCAE_DATA_DIR", "data")) / "gatv2.pt",
    )
    args = parser.parse_args()
    print(
        train_and_save(
            episodes_count=args.episodes,
            epochs=args.epochs,
            lr=args.lr,
            resume_path=args.resume,
            output_path=args.output,
        )
    )
