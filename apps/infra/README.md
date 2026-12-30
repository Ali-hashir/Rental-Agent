# Local setup

Start with the [V1 instructions](../api/README.md) or the [V2 instructions](../../rental-agent-v2/README.md). In both versions, FastAPI serves the browser page.

The Compose file here describes an earlier layout. Its build targets assume a separate web directory and Dockerfiles that are absent from this checkout. Neither version needs this Compose stack to start the browser page or run the offline tests.
