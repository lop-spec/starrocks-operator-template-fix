# Operator proxy headless first hop

Builds pinned upstream Operator 1.9.7 (036fdd502ee78b091b3ff18a0dcbbd083baaedc7). The proxy now resolves the FE headless search service for its initial connection, avoiding mixed Service-VIP and Pod-IP TCP tuples across internal redirects. The four previously released HTTP/1.1 and Content-Length fixes remain. No FE/BE changes or credentials. CI exercises DNS-based first-hop resolution, two FE redirects, begin/load/prepare/commit/rollback forwarding, and intact JSON request bodies.
