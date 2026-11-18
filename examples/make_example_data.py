"""Writes examples/example_data.csv: a simulated two-class dataset
(80 samples, 600 genes in 30 co-expression modules, 3 modules differ between
the classes, about 1% missing values). For trying the toolbox only."""
import os
import numpy as np
import pandas as pd


def make(n_samples=80, n_genes=600, n_modules=30, n_informative=3, effect=1.0,
         noise=1.0, missing=0.01, seed=0):
    rng = np.random.default_rng(seed)
    y = np.array([0] * (n_samples * 3 // 5) + [1] * (n_samples - n_samples * 3 // 5))
    rng.shuffle(y)
    module = rng.integers(0, n_modules, n_genes)
    latent = rng.standard_normal((n_samples, n_modules))
    latent[:, :n_informative] += effect * (y[:, None] - 0.5) * 2
    X = latent[:, module] * rng.uniform(0.5, 1.5, n_genes) \
        + noise * rng.standard_normal((n_samples, n_genes)) + rng.uniform(4, 12, n_genes)
    X[rng.random(X.shape) < missing] = np.nan
    df = pd.DataFrame(X, columns=[f"gene_{i:04d}" for i in range(n_genes)]).round(4)
    df.insert(0, "sample", [f"S{i:03d}" for i in range(n_samples)])
    df["class"] = np.where(y == 1, "case", "control")
    return df


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "example_data.csv")
    make().to_csv(out, index=False)
    print("written:", out)
