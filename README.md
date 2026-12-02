# Operator nginx template correction

Builds upstream StarRocks Kubernetes Operator 1.9.7 at commit 036fdd502ee78b091b3ff18a0dcbbd083baaedc7 with only four template additions: upstream HTTP/1.1 and clearing Content-Length in the three body-disabled FE routes.

The original runtime base is pinned by digest. No cluster credentials or deployment automation are present. CI tests two internal 307 hops, empty FE request bodies, and the intact final BE body. The artifact contains a Docker image archive, hashes and evidence.
