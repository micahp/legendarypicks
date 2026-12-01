import os
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.nfl_sequence import gridiron_bridge as bridge


def test_qb_attribute_experiment_is_explicit(tmp_path):
    (tmp_path / '.git').mkdir()
    with patch.dict(os.environ, {}, clear=True), patch.object(bridge.subprocess, 'check_output', side_effect=[bridge.ENGINE_COMMIT + '\n', '']):
        assert bridge._check_engine(tmp_path) == bridge.ENGINE_COMMIT
    with patch.dict(os.environ, {'GRIDIRON_QB_ATTRIBUTES': bridge.QB_ATTRIBUTE_VERSION}, clear=True):
        with patch.object(bridge.subprocess, 'check_output', side_effect=[bridge.QB_ATTRIBUTE_RESEARCH_COMMIT + '\n', '']):
            assert bridge._check_engine(tmp_path) == bridge.QB_ATTRIBUTE_RESEARCH_COMMIT
        with patch.object(bridge.subprocess, 'check_output', return_value=bridge.ENGINE_COMMIT + '\n'):
            with pytest.raises(ValueError, match='commit_mismatch'):
                bridge._check_engine(tmp_path)
        with pytest.raises(ValueError, match='ordinary_placement'):
            bridge._check_engine(tmp_path, exact_legal_placement=True)
    with patch.dict(os.environ, {'GRIDIRON_QB_ATTRIBUTES': 'unknown'}, clear=True):
        with pytest.raises(ValueError, match='experiment_unknown'):
            bridge._check_engine(tmp_path)


def test_candidate_is_not_admitted_by_default(tmp_path):
    (tmp_path / '.git').mkdir()
    with patch.dict(os.environ, {}, clear=True), patch.object(bridge.subprocess, 'check_output', return_value=bridge.QB_ATTRIBUTE_RESEARCH_COMMIT + '\n'):
        with pytest.raises(ValueError, match='commit_mismatch'):
            bridge._check_engine(tmp_path)
