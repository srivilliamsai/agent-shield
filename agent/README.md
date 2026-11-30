# Agent runtime

The [Runtime entrypoint](runtime_app.py) loads deployment configuration and starts a contained Box worker for each customer turn. The [worker](boxed_worker.py) discovers Gateway tools, runs the Strands agent, and writes the reply back to the trusted host.

| File | Where to look |
| --- | --- |
| [`agent.py`](agent.py) | Model selection, support instructions, tool client, and conversation memory. |
| [`box_policy.dw`](box_policy.dw) | Allowed network routes for the model, memory, and customer Gateway. |
| [`steering.py`](steering.py) | The response reviewer used by the deployed agent. |

For the host and worker boundary, see [Runtime isolation](../docs/architecture.md#runtime-isolation). For tests of the launcher, see [Local verification](../tests/README.md).
