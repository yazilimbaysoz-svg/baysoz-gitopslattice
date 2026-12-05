"""Offline GitOps reconciliation-graph oracle for Argo CD and Flux.

This package is maintained by Baysöz Labs (baysozlabs@proton.me) and is
distributed under the MIT license. It performs deterministic, offline static
analysis of Argo CD and Flux control-plane manifests; it never contacts a
cluster, an API server, or a network endpoint.
"""

from __future__ import annotations

__version__ = "1.0.0"
__author__ = "Baysöz Labs"
__email__ = "baysozlabs@proton.me"
__license__ = "MIT"

__all__ = ["__author__", "__email__", "__license__", "__version__"]
