"""Test the checkout built by the public workflow, including its edition handshake."""

import os

from tasks.s11.run import IMAGE

# The public workflow still tags its fresh build with the original CI label.
# Production and local tests use the release tag. init() checks the edition
# inside either image before any commands are sent.
TEST_IMAGE = "longworkmem-grayhaven:5.1" if os.getenv("GITHUB_ACTIONS") == "true" else IMAGE
