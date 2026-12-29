# MKV Toolkit specifications

Start with [redesign.md](redesign.md) for the current window. It takes precedence
over the [original specification](../SPEC.md) wherever the two differ.
The [reference implementation](../reference/mkvtoolkit.py) defines the remaining
text, ordering and edge cases.

## Porting archive

These files stay at their original paths because the specifications refer to them.

- [contract/](contract/) contains the starting types and manifests for the port,
  including the later [redesign contracts](contract/redesign/). The compiled
  definitions live in [media/](../media/), [app/](../app/) and [win/](../win/).
- [probes/](probes/) contains small experiments that established how the compiler,
  Windows and the UI toolkit behaved during the port.
- [harness.py](harness.py) is the early reference harness. Use
  [tools/golden.py](../tools/golden.py) to regenerate the current fixtures.

The [mockups](mockups/) remain design inputs. The fill generator reads
[fill.png](mockups/fill.png) directly.
