from bluesky.plans import count
from bluesky_tiled_plugins import TiledWriter
from tiled.client import from_uri
from tiled.server import SimpleTiledServer


def test_encoder_run_round_trips_through_tiled(tmp_path, encoder_acquisition):
    RE, encoder = encoder_acquisition
    with SimpleTiledServer(directory=tmp_path) as server:
        client = from_uri(server.uri)
        with client.context:
            (uid,) = RE(count([encoder], num=2), TiledWriter(client))
            run = client[uid]
            assert run.metadata["start"]["uid"] == uid
            assert run.metadata["stop"]["exit_status"] == "success"
            assert list(run["primary"].read()["encoder"].values) == [2.75, 2.75]
