from bluesky.plans import count


def test_encoder_readback_and_configuration_in_run(encoder_acquisition):
    RE, encoder = encoder_acquisition
    documents = []
    RE(count([encoder]), lambda name, doc: documents.append((name, doc)))

    descriptor = next(doc for name, doc in documents if name == "descriptor")
    event = next(doc for name, doc in documents if name == "event")
    assert event["descriptor"] == descriptor["uid"]
    assert event["data"] == {"encoder": 2.75}
    assert descriptor["hints"]["encoder"]["fields"] == ["encoder"]
    assert descriptor["configuration"]["encoder"]["data"]["encoder-motor_egu"] == "mm"
