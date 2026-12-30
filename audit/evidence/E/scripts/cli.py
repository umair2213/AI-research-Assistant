"""CLI entry point against the fake LLM: cli.py <topic words...>"""
import sys
from common import *
import patch_llm  # noqa
import main
sys.argv = ["main.py", *sys.argv[1:]]
main.main()
