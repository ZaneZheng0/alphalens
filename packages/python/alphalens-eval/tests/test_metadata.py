from alphalens_eval import EvaluationPackageInfo


def test_live_model_tests_are_disabled_by_default() -> None:
    package = EvaluationPackageInfo()

    assert package.live_model_tests_enabled is False
