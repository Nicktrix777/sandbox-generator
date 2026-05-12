"""
execution/docker_client.py — TLS-aware Docker client factory.

Reads DOCKER_HOST / DOCKER_TLS_VERIFY / DOCKER_CERT_PATH from the
environment (set by docker-compose for dind) so the production service
and tests can use the same code path.
"""
from __future__ import annotations

import os
import docker


def make_docker_client() -> docker.DockerClient:
    """
    Build a DockerClient from environment variables.

    Production (dind via TLS):
        DOCKER_HOST=tcp://dind:2376
        DOCKER_TLS_VERIFY=1
        DOCKER_CERT_PATH=/certs/client

    Tests / local (no dind):
        Unset env → falls back to docker.from_env() which uses the local socket.
    """
    host = os.environ.get("DOCKER_HOST")
    tls_verify = os.environ.get("DOCKER_TLS_VERIFY", "0") == "1"
    cert_path = os.environ.get("DOCKER_CERT_PATH")

    if host and tls_verify and cert_path:
        tls_config = docker.tls.TLSConfig(
            client_cert=(
                os.path.join(cert_path, "cert.pem"),
                os.path.join(cert_path, "key.pem"),
            ),
            ca_cert=os.path.join(cert_path, "ca.pem"),
            verify=True,
        )
        return docker.DockerClient(base_url=host, tls=tls_config)

    # local / CI fallback
    return docker.from_env()
