import pytest
from pydantic import ValidationError

from ideogram_manager.privacy import PrivacyProfile
from ideogram_manager.profiles import RunProfile, bind_private_identity

pytestmark = pytest.mark.offline


def test_profile_binding_keeps_opaque_identity_separate_from_run_settings():
    profile = RunProfile(profile="colab", workflow="ideogram", input_set="fixture", devices=["colab-l4"], seed=1, variants=1)
    bound = bind_private_identity(profile, profile_id="profile-fixture-001", destination_id="destination-fixture-001")
    assert bound["profile"]["workflow"] == "ideogram"
    assert bound["profile_id"] == "profile-fixture-001"
    assert "rclone_remote_alias" not in bound["profile"]


def test_private_profile_binding_is_immutable_and_rejects_paths():
    binding = PrivacyProfile(profile_id="profile-fixture-001", destination_id="destination-fixture-001", rclone_remote_alias="drive", config_revision=2)
    assert binding.binding_key().startswith("profile-fixture-001:destination-fixture-001:")
    with pytest.raises(ValidationError):
        binding.profile_id = "other"
    with pytest.raises(ValidationError):
        PrivacyProfile(profile_id="/home/user", destination_id="destination-fixture-001", rclone_remote_alias="drive", config_revision=1)
