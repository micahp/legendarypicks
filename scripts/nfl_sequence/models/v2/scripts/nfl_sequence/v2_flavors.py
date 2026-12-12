"""The reconciled V2 flavors. A flavor is fixed when the model is exported; no run passes these as options.

Every flavor turns off the same three streak layers and differs only in its row-conditioning mode.
"""
STREAK_LAYERS_OFF = ('current_streak_context', 'league_streak_splits', 'team_streak_splits')

FLAVORS = {
    'simplified': 'disabled',
    'support-aware': 'support_aware',
    'soft': 'soft',
}


def row_conditioning(flavor):
    """The row-conditioning mode of one flavor."""
    return FLAVORS[flavor]


def flavor_args(flavor):
    """The engine flags of one flavor, in the order the registry lists them."""
    args = ['--experimental-row-conditioning', row_conditioning(flavor)]
    for layer in STREAK_LAYERS_OFF:
        args += ['--slc-disable-layer', layer]
    return args
