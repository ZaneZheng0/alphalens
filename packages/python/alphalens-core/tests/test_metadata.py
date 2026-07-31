from alphalens_core import PackageMetadata


def test_package_metadata_is_immutable() -> None:
    metadata = PackageMetadata(name="alphalens-core", version="0.1.0")

    assert metadata.model_dump() == {
        "name": "alphalens-core",
        "version": "0.1.0",
    }
