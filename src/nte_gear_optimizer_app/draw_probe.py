"""Read-only result-card observations; no GL calls, callbacks or warm-up."""

import weakref

SCOPE = (
    'Read-only Texture.id before/after draw and cached widget visibility. '
    'A newly observed GL name is allocation evidence, not upload timing. '
    'Uploads into existing GL names are UNVERIFIED. No texture.bind/pixels, '
    'GPU fence, canvas callback or forced redraw.'
)


class DrawProbe:
    def __init__(self):
        self.cards = []
        self.textures = []
        self.visible = set()
        self.seen_visible = set()
        self.last_textures = {}
        self.sample = None

    def prepare(self, body):
        # Called only by the established idle tree sampler, never in a gesture.
        self.cards = [
            (
                weakref.ref(w),
                {
                    'uid': w.uid,
                    'class': type(w).__name__,
                    'label': next(
                        (
                            str(getattr(x, '_nte_diagnostic_label', x.text))[:120]
                            for x in w.walk()
                            if getattr(x, 'text', '')
                        ),
                        '',
                    ),
                },
            )
            for w in body.children
        ]
        self.textures = [
            (weakref.ref(w), w.uid) for w in body.walk() if hasattr(w, 'texture')
        ]

    def before(self, scroll, rectangle, intersects):
        viewport = rectangle(scroll)
        visible = {
            meta['uid']
            for ref, meta in self.cards
            if (w := ref()) is not None and intersects(rectangle(w), viewport)
        }
        first = visible - self.seen_visible
        entering = visible - self.visible
        self.visible = visible
        self.seen_visible.update(visible)
        before = {}
        changed = []
        for ref, uid in self.textures:
            w = ref()
            texture = getattr(w, 'texture', None) if w is not None else None
            if texture is None:
                continue
            current = (id(texture), texture.id)
            before[uid] = current
            previous = self.last_textures.get(uid)
            if previous != current:
                changed.append({'uid': uid, 'previous': previous, 'current': current})
        self.sample = {
            'visible_cards': sorted(visible),
            'entering_cards': sorted(entering),
            'first_visible_cards': sorted(first),
            'texture_changes': changed,
            'textures_before': before,
        }

    def after(self):
        if self.sample is None:
            return None
        sample, self.sample = self.sample, None
        before = sample.pop('textures_before')
        allocations = []
        for ref, uid in self.textures:
            w = ref()
            texture = getattr(w, 'texture', None) if w is not None else None
            if texture is None:
                continue
            current = (id(texture), texture.id)
            previous = before.get(uid)
            if (
                previous is not None
                and previous[0] == current[0]
                and previous[1] != current[1]
            ):
                allocations.append(
                    {'uid': uid, 'before': previous[1], 'after': current[1]}
                )
            self.last_textures[uid] = current
        sample['gl_name_changes_during_draw'] = allocations
        sample['cards_sampled'] = len(self.cards)
        sample['textures_sampled'] = len(before)
        return sample
