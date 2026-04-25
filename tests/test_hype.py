import pytest
from hype import compute_hype_score, compute_signal


def test_rank_1_max_score():
    score = compute_hype_score(rank=1, reddit_positive=100, reddit_negative=0)
    assert score > 85


def test_rank_20_low_score():
    score = compute_hype_score(rank=20, reddit_positive=0, reddit_negative=100)
    assert score < 15


def test_score_range():
    score = compute_hype_score(rank=10, reddit_positive=50, reddit_negative=50)
    assert 0 <= score <= 100


def test_signal_fade():
    signal = compute_signal(hype_score=90, mention_ratio=0.8)
    assert signal == "FADE"


def test_signal_dip_buy():
    signal = compute_signal(hype_score=10, mention_ratio=0.2)
    assert signal == "DIP_BUY"


def test_signal_no_edge():
    signal = compute_signal(hype_score=50, mention_ratio=0.5)
    assert signal == "NO_EDGE"


def test_zero_mentions_no_crash():
    score = compute_hype_score(rank=5, reddit_positive=0, reddit_negative=0)
    assert 0 <= score <= 100
