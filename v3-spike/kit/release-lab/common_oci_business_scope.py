def common_profile(common_pins):
    """Explicit named business runner only, fixed producer and reviewed pins."""
    from common_oci_cold_receiver import base_identity as signed_identity
    return signed_identity(*common_pins,business=True)
