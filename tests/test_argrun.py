"""argrun.split_args — 워크플로 입력 문자열 분할(코드리뷰 12/6 2차 P2)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argrun import split_args  # noqa: E402


def test_keeps_quoted_and_drops_comment():
    assert split_args('ep2 --topic "겨울 산책" # 메모') == ["ep2", "--topic", "겨울 산책"]


def test_plain_request_line():
    assert split_args("계란-흰자-분리기 # run13 토끼 발판") == ["계란-흰자-분리기"]


def test_unbalanced_quote_falls_back():
    assert split_args("ep2 --topic it's") == ["ep2", "--topic", "it's"]


def test_no_command_substitution():
    assert split_args("a $(whoami) *") == ["a", "$(whoami)", "*"]


def test_empty():
    assert split_args("") == []
