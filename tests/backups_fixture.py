"""His backups, set the one way Settings sets them: beside each level's AI under AI routing (brainroute.save_by_level)."""
from taskuary import brainroute


def set_backups(store, picks, levels=('quick', 'normal', 'hard')) -> None:
    "`picks` ('cli:codex, connector:3' or a list) as the backups of every level named - '' or [] is none."
    ps = [p.strip() for p in (picks.split(',') if isinstance(picks, str) else picks) if p.strip()]
    brainroute.save_by_level(store, {**{l: {'pick': v['pick'], 'model': v['model'], 'backups': v['backups']} for l, v in brainroute._levels(store).items()},
                                     **{l: {**brainroute._levels(store).get(l, {}), 'backups': ps} for l in levels}})
