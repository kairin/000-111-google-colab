"""Independent pre-allocation observations with synthetic endpoints."""

import pytest

from ideogram_manager.preflight import computation_proof, synthetic_kernel
from ideogram_manager.terminal import rehearse

pytestmark = pytest.mark.offline


@pytest.mark.parametrize(
    "fault",
    [
        "manifest",
        "changed_asset",
        "probe_write",
        "probe_return",
        "missing_model",
        "schema",
        "wrong_account",
        "capability",
        "quota",
    ],
)
def test_bad_preflight_never_allocates(private_root, fault):
    report = rehearse(private_root, fault=fault)
    assert report["allocations"] == 0
    assert report["job"]["state"] == "held"


def test_runtime_calculation_required(private_root):
    result = rehearse(private_root, fault="calculation")
    assert result["allocations"] == 1
    assert result["job"]["execution"] == "held"
    assert result["job"]["release"] == "released"


def test_calculation_rejects_boolean_replay_and_wrong_device():
    responses = []

    def remember(gpu, nonce, x, y):
        responses.append(synthetic_kernel(gpu, nonce, x, y))
        return responses[0]

    assert computation_proof("L4", remember)["cuda"] is True
    with pytest.raises(ValueError):
        computation_proof("L4", remember)
    for provider in (
        lambda *_: True,
        lambda gpu, nonce, x, y: synthetic_kernel("T4", nonce, x, y),
    ):
        with pytest.raises(ValueError):
            computation_proof("L4", provider)


def test_readback_cannot_replay_first_challenge():
    from ideogram_manager.preflight import check_writers

    written = []
    with pytest.raises(ValueError):
        check_writers(
            written.append, lambda: written[0], written.append, lambda: written[0]
        )
    assert len(written) == 2 and written[0] != written[1]
