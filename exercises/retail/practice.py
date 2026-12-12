"""Complete independently. Run python exercises/retail/practice.py."""


def training_indices(target, availability):
    """Return increasing indices of usable targets under the benchmark embargo."""
    raise NotImplementedError


def shrink(x, y, penalty):
    """Scalar ridge through the origin. Return the fitted slope."""
    raise NotImplementedError


def pooled(cells):
    """Input country -> commodity -> series -> list of absolute errors, all nonempty."""
    raise NotImplementedError


if __name__ == "__main__":
    assert training_indices(5, [True, False, True, True, True, True]) == [0, 2, 3]
    assert abs(shrink([1, 2], [2, 4], 5) - 1) < 1e-12
    sample = {"A": {"maize": {"a": [0, 2], "b": [3]}, "rice": {"c": [4]}}, "B": {"rice": {"d": [1]}}}
    assert abs(pooled(sample) - 2) < 1e-12
    print("Three checks passed")
