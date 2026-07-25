"""
Unit tests for error classification and failure domain (P2-04).
"""

from oryn_generation.domain.failures import (
    ErrorClass,
    SHOULD_FALLBACK,
    SHOULD_RETRY,
    classify_http_error,
)


class TestErrorClassification:
    def test_401_is_auth(self):
        assert classify_http_error(401) == ErrorClass.AUTH

    def test_403_is_auth(self):
        assert classify_http_error(403) == ErrorClass.AUTH

    def test_429_is_rate_limited(self):
        assert classify_http_error(429) == ErrorClass.RATE_LIMITED

    def test_500_is_transient(self):
        assert classify_http_error(500) == ErrorClass.TRANSIENT

    def test_502_is_transient(self):
        assert classify_http_error(502) == ErrorClass.TRANSIENT

    def test_422_is_invalid_input(self):
        assert classify_http_error(422) == ErrorClass.INVALID_INPUT

    def test_400_no_policy_signal_is_invalid_input(self):
        assert classify_http_error(400, body="bad request") == ErrorClass.INVALID_INPUT

    def test_400_with_content_policy_signal(self):
        assert (
            classify_http_error(400, body="content policy violation") == ErrorClass.CONTENT_POLICY
        )


class TestRetryFallbackPolicy:
    def test_auth_not_retried_but_fallback(self):
        assert SHOULD_RETRY[ErrorClass.AUTH] is False
        assert SHOULD_FALLBACK[ErrorClass.AUTH] is True

    def test_rate_limited_retried_and_fallback(self):
        assert SHOULD_RETRY[ErrorClass.RATE_LIMITED] is True
        assert SHOULD_FALLBACK[ErrorClass.RATE_LIMITED] is True

    def test_transient_retried_and_fallback(self):
        assert SHOULD_RETRY[ErrorClass.TRANSIENT] is True
        assert SHOULD_FALLBACK[ErrorClass.TRANSIENT] is True

    def test_content_policy_neither_retried_nor_fallback(self):
        assert SHOULD_RETRY[ErrorClass.CONTENT_POLICY] is False
        assert SHOULD_FALLBACK[ErrorClass.CONTENT_POLICY] is False

    def test_invalid_input_no_retry_no_fallback(self):
        assert SHOULD_RETRY[ErrorClass.INVALID_INPUT] is False
        assert SHOULD_FALLBACK[ErrorClass.INVALID_INPUT] is False

    def test_budget_exceeded_no_retry_no_fallback(self):
        assert SHOULD_RETRY[ErrorClass.BUDGET_EXCEEDED] is False
        assert SHOULD_FALLBACK[ErrorClass.BUDGET_EXCEEDED] is False

    def test_deadline_exceeded_no_retry_no_fallback(self):
        assert SHOULD_RETRY[ErrorClass.DEADLINE_EXCEEDED] is False
        assert SHOULD_FALLBACK[ErrorClass.DEADLINE_EXCEEDED] is False
