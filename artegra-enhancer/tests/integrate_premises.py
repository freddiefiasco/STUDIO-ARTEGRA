"""v6b:integrate: the premises the early interface lane's tests stand on, as the merged planner gives them at v6 3a3c205d
(5.0.1's memory model with 5.0.2's routing; v6b:memory-port). Found by calling the planner (the builders' own
machine_media_record over a grid of sizes and aspects), not by estimate:

- the 64 GB PC (cap 59.0) plans 2x of every fixture image (3.6 to 11.5 MP) at its full setting, and lightens 2x of a
  4600 x 2875 image (13.2 MP; 2x is lightened there for inputs of about 13 to 16.4 MP);
- no fixture image gives Bolt's 'memory' reason on the 64 GB PC any more; the 32 GB PC does, for small images: 2x of a
  2048 x 1280 or a 1920 x 1080 image is planned there with a lighter setting (ram_limited) and Bolt refuses it for this
  computer's memory ('memory': a bigger computer could run it in Bolt), while 2x of a 1200 x 750 image runs in Bolt;
- the 32 GB PC (cap 29.3) refuses 2x of every fixture image (6 MP and more; Bolt says 'memory_all': neither mode fits).

The early lane's tests were written on the engine port's P0 model (3840 x 2400 lightened at 64 GB with a Bolt 'memory'
refusal; every scale refused at 32 GB); each re-based test keeps the behaviour it covered on an image that still shows it.
"""
from __future__ import annotations

LIGHT = (4600, 2875)          # 2x lightened on the 64 GB PC (and on the 12 GB card PC, the same cap)
SMALL_32 = (2048, 1280)       # 2x planned lighter on the 32 GB PC, and Bolt refused for memory
BOLT_OK_32 = (1200, 750)      # 2x in Bolt on the 32 GB PC


def record(machine, w, h, i=0, name=None):
    """An /api/inputs item for image index i at w x h on the machine, planned by the service's own code."""
    from tools import early_wp3_screens as E
    from tools import v6_screens as V
    return E.machine_media_record(i, name or V.IMAGES[i][0], w, h, machine)


def with_size(fx, machine, i, size):
    """fx with image i's record planned again at size (w, h), in place; returns fx."""
    from tools import v6_screens as V
    items = fx["inputs"]["items"]
    for k, rec in enumerate(items):
        if rec.get("id") == V.mid(i):
            items[k] = record(machine, size[0], size[1], i=i, name=rec.get("name"))
            return fx
    raise KeyError(i)

