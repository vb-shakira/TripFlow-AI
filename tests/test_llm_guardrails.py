from llm_client import contains_unsupported_inference


def test_unsupported_llm_inferences_are_detected():
    assert contains_unsupported_inference("This central area may be convenient for travellers.")
    assert contains_unsupported_inference("The rating indicates quality accommodation.")
    assert contains_unsupported_inference("We can proceed with booking this hotel.")
    assert not contains_unsupported_inference("The verified rating is 4.3 out of 5.")
