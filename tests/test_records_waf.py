"""The county's AWS WAF CAPTCHA page must surface as CaptchaWall, not a raw 405."""
import email.message
import urllib.error
import urllib.request
from unittest.mock import patch

import pytest

from boydclips import records


def _http_error(code, waf=None):
    hdrs = email.message.Message()
    if waf:
        hdrs["x-amzn-waf-action"] = waf
    return urllib.error.HTTPError("https://portal/x", code, "Not Allowed", hdrs, None)


def test_waf_405_is_a_captcha_wall():
    req = urllib.request.Request("https://portal/x")
    with patch.object(urllib.request, "urlopen", side_effect=_http_error(405, "captcha")):
        with pytest.raises(records.CaptchaWall):
            records._portal_open(req)


def test_plain_http_error_is_unchanged():
    req = urllib.request.Request("https://portal/x")
    with patch.object(urllib.request, "urlopen", side_effect=_http_error(500)):
        with pytest.raises(urllib.error.HTTPError):
            records._portal_open(req)


def test_captcha_wall_is_a_records_error():
    # priors and callers already catch RecordsError / Exception and fall back
    assert issubclass(records.CaptchaWall, records.RecordsError)
