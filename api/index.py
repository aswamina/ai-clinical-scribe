"""Vercel entry point.

All backend logic lives in api/server.py, which the AWS Docker image runs
directly with uvicorn. Vercel serves this file as a Python function, and
vercel.json rewrites every /api/* request here, so both hosts expose the
same routes: /api/consultation, /api/transcribe and /health.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from server import app  # noqa: E402,F401
