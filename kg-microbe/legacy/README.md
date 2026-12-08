# Historical KG-Microbe materials

- `notebooks/` preserves the earlier 10-class models and the historical data partitioning and mining workflow. The legacy CatBoost notebook's unlabeled-organism export has a class-index decoding issue. The current 40-output evaluation uses a separate implementation.

These notebooks retain their historical paths and assumptions, including references to the older RDF snapshot. Use the [current evaluation instructions](../README.md) to reproduce the reported scores from the frozen partitions.
