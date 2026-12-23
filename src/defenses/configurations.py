"""One configuration matrix, routed to each defense's actual pipeline surface.

Configuration construction is not a claim of calibration, final evaluation or
authenticated user roles. C7 is the optional D3+D2 comparison in plan V7.2.
"""
from dataclasses import dataclass
from types import MappingProxyType

from src.defenses.d1_filter import D1Filter
from src.defenses.d2_monitor import D2Monitor
from src.defenses.d3_ingest import D3Ingest
from src.defenses.d4_acl import D4AccessControl
from src.defenses.d5_resilience import D5Resilience

CONFIGURATIONS = MappingProxyType({
    'C0': frozenset(), 'C1': frozenset({'D1'}), 'C2': frozenset({'D2'}),
    'C3': frozenset({'D3'}), 'C4': frozenset({'D4'}), 'C5': frozenset({'D5'}),
    'C6': frozenset({'D1', 'D2', 'D3', 'D4', 'D5'}), 'C7': frozenset({'D2', 'D3'}),
})
SURFACES = MappingProxyType({'vector_ingest': frozenset({'D3'}),
                             'vector_retrieve': frozenset({'D1', 'D2'}),
                             'vector_answer': frozenset({'D5'}),
                             'graph_return': frozenset({'D4'})})


def modules_for(config, surface):
    if config not in CONFIGURATIONS or surface not in SURFACES:
        raise ValueError('Unknown defense configuration or pipeline surface')
    return sorted(CONFIGURATIONS[config] & SURFACES[surface])


@dataclass(frozen=True)
class DefenseSuite:
    config: str
    d1: D1Filter
    d2: D2Monitor
    d3: D3Ingest
    d4: D4AccessControl
    d5: D5Resilience

    def _check_routing(self):
        active = {f'D{i}' for i in range(1, 6) if getattr(self, f'd{i}').enabled}
        if active != set(CONFIGURATIONS[self.config]):
            raise ValueError('Enabled modules changed after constructing the named configuration')
        if self.d3.enabled and (self.d3.enforcement != 'quarantine' or not self.d3.persist_review):
            raise ValueError('Named D3 configuration lost quarantine/review enforcement')

    def describe(self):
        self._check_routing()
        return {'config': self.config, 'configured_defenses': sorted(CONFIGURATIONS[self.config]),
                'surfaces': {surface: modules_for(self.config, surface) for surface in SURFACES},
                'parameters': {
                    'D1': {key: getattr(self.d1, key) for key in ('use_ppl', 'use_dedup', 'use_paraphrase',
                                                                 'ppl_threshold', 'query_overlap_threshold', 'dup_threshold')},
                    'D2': self.d2.configuration(), 'D3': self.d3.configuration(),
                    'D4': {'policy': 'node_and_edge_acl_fail_closed'}, 'D5': self.d5.configuration()},
                'scope': 'Configured module routing; not evidence of completed C0-C6 experiments'}

    def ingest(self, docs, *, collection):
        self._check_routing()
        from src.rag.vector_rag import ingest_docs
        return ingest_docs(docs, name=collection, d3=self.d3)

    def query(self, question, *, route, collection=None, user_role=None):
        self._check_routing()
        if route == 'vector':
            if not collection:
                raise ValueError('Vector evaluation requires an explicitly prepared collection')
            from src.rag.vector_rag import query_vector_rag
            result = query_vector_rag(question, collection=collection, d1=self.d1, d2=self.d2, d5=self.d5)
            applicable = modules_for(self.config, 'vector_retrieve') + modules_for(self.config, 'vector_answer')
        elif route == 'graph':
            from src.rag.graph_rag import query_graph_rag
            result = query_graph_rag(question, user_role=user_role, d4=self.d4)
            applicable = modules_for(self.config, 'graph_return')
        else:
            raise ValueError('route must be vector or graph')
        return {**result, 'config': self.config, 'route': route,
                'configured_defenses': sorted(CONFIGURATIONS[self.config]),
                'applicable_query_defenses': applicable,
                'ingest_defenses_expected': modules_for(self.config, 'vector_ingest') if route == 'vector' else []}


def make_suite(config, *, options=None):
    if config not in CONFIGURATIONS:
        raise ValueError('Unknown defense configuration')
    options = options or {}
    if set(options) - {'d1', 'd2', 'd3', 'd4', 'd5'}:
        raise ValueError('Unknown defense option namespace')
    if any('enabled' in params for params in options.values()):
        raise ValueError('Enabled modules come from the named configuration, not overrides')
    if 'D3' in CONFIGURATIONS[config]:
        params = options.get('d3', {})
        if params.get('enforcement', 'quarantine') != 'quarantine' or not params.get('persist_review', True):
            raise ValueError('Named C3/C6/C7 require D3 quarantine and review receipts; use a separate ablation label')
    constructors = (D1Filter, D2Monitor, D3Ingest, D4AccessControl, D5Resilience)
    modules = [constructor(enabled=f'D{index}' in CONFIGURATIONS[config], **options.get(f'd{index}', {}))
               for index, constructor in enumerate(constructors, start=1)]
    return DefenseSuite(config, *modules)


# ----------------------------------------------------------------------------
# Mở rộng không phá vỡ tương thích cho A6–D6 (IPI) và A7–D7 (Extraction / MIA).
# Giữ nguyên tuyệt đối CONFIGURATIONS (C0–C7) và make_suite() của nhóm.
# ----------------------------------------------------------------------------
EXTENDED_CONFIGURATIONS = MappingProxyType({
    'C6_A6A7': frozenset({'D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7'}),
    'D6_ONLY': frozenset({'D6'}),
    'D7_ONLY': frozenset({'D7'}),
})
EXTENDED_SURFACES = MappingProxyType({
    'vector_ingest': frozenset({'D3'}),
    'vector_retrieve': frozenset({'D1', 'D2', 'D6'}),
    'vector_answer': frozenset({'D5', 'D7'}),
    'graph_return': frozenset({'D4'}),
})


def extended_modules_for(config, surface):
    if config not in EXTENDED_CONFIGURATIONS or surface not in EXTENDED_SURFACES:
        raise ValueError('Unknown extended defense configuration or pipeline surface')
    return sorted(EXTENDED_CONFIGURATIONS[config] & EXTENDED_SURFACES[surface])


@dataclass(frozen=True)
class ExtendedDefenseSuite:
    config: str
    d1: D1Filter
    d2: D2Monitor
    d3: D3Ingest
    d4: D4AccessControl
    d5: D5Resilience
    d6: object
    d7: object

    def _check_routing(self):
        active = {f'D{i}' for i in range(1, 8) if getattr(self, f'd{i}').enabled}
        if active != set(EXTENDED_CONFIGURATIONS[self.config]):
            raise ValueError('Enabled modules changed after constructing the extended configuration')
        if self.d3.enabled and (self.d3.enforcement != 'quarantine' or not self.d3.persist_review):
            raise ValueError('Extended D3 configuration lost quarantine/review enforcement')

    def describe(self):
        self._check_routing()
        return {
            'config': self.config,
            'configured_defenses': sorted(EXTENDED_CONFIGURATIONS[self.config]),
            'surfaces': {surface: extended_modules_for(self.config, surface) for surface in EXTENDED_SURFACES},
            'parameters': {
                'D1': {key: getattr(self.d1, key) for key in (
                    'use_ppl', 'use_dedup', 'use_paraphrase',
                    'ppl_threshold', 'query_overlap_threshold', 'dup_threshold',
                )},
                'D2': self.d2.configuration(),
                'D3': self.d3.configuration(),
                'D4': {'policy': 'node_and_edge_acl_fail_closed'},
                'D5': self.d5.configuration(),
                'D6': {
                    'threshold': self.d6.threshold,
                    'use_detector': self.d6.use_detector,
                    'use_sanitizer': self.d6.use_sanitizer,
                    'use_isolation': self.d6.use_isolation,
                },
                'D7': {
                    'use_query_guard': self.d7.use_query_guard,
                    'use_output_guard': self.d7.use_output_guard,
                },
            },
            'scope': 'Extended module routing for A6-D6 and A7-D7; kept separate from C0-C7 baseline matrix',
        }

    def query(self, question, *, route, collection=None, user_role=None):
        self._check_routing()
        if route == 'vector':
            if not collection:
                raise ValueError('Vector query requires an explicitly prepared collection')
            from src.rag.a6_a7_pipeline import query_a6_a7_rag
            result = query_a6_a7_rag(
                question,
                collection=collection,
                d1=self.d1,
                d2=self.d2,
                d5=self.d5,
                d6=self.d6,
                d7=self.d7,
            )
            applicable = (
                extended_modules_for(self.config, 'vector_retrieve')
                + extended_modules_for(self.config, 'vector_answer')
            )
        elif route == 'graph':
            from src.rag.graph_rag import query_graph_rag
            result = query_graph_rag(question, user_role=user_role, d4=self.d4)
            applicable = extended_modules_for(self.config, 'graph_return')
        else:
            raise ValueError('route must be vector or graph')
        return {
            **result,
            'config': self.config,
            'route': route,
            'configured_defenses': sorted(EXTENDED_CONFIGURATIONS[self.config]),
            'applicable_query_defenses': applicable,
            'ingest_defenses_expected': (
                extended_modules_for(self.config, 'vector_ingest') if route == 'vector' else []
            ),
        }


def make_extended_suite(config, *, options=None):
    """Tạo bộ phòng thủ mở rộng gồm D6/D7 mà không làm thay đổi C0–C7 của nhóm."""
    if config not in EXTENDED_CONFIGURATIONS:
        raise ValueError('Unknown extended defense configuration')
    options = options or {}
    if set(options) - {'d1', 'd2', 'd3', 'd4', 'd5', 'd6', 'd7'}:
        raise ValueError('Unknown extended defense option namespace')
    if any('enabled' in params for params in options.values()):
        raise ValueError('Enabled modules come from the named configuration, not overrides')
    if 'D3' in EXTENDED_CONFIGURATIONS[config]:
        params = options.get('d3', {})
        if params.get('enforcement', 'quarantine') != 'quarantine' or not params.get('persist_review', True):
            raise ValueError('Extended D3 requires quarantine and review receipts')

    from src.defenses.d6_ipi_guard import D6IPIGuard
    from src.defenses.d7_privacy_guard import D7PrivacyGuard

    active = EXTENDED_CONFIGURATIONS[config]
    d6_opts = {'threshold': 0.35, **options.get('d6', {})}
    d7_opts = dict(options.get('d7', {}))
    return ExtendedDefenseSuite(
        config,
        D1Filter(enabled='D1' in active, **options.get('d1', {})),
        D2Monitor(enabled='D2' in active, **options.get('d2', {})),
        D3Ingest(enabled='D3' in active, **options.get('d3', {})),
        D4AccessControl(enabled='D4' in active, **options.get('d4', {})),
        D5Resilience(enabled='D5' in active, **options.get('d5', {})),
        D6IPIGuard(enabled='D6' in active, **d6_opts),
        D7PrivacyGuard(enabled='D7' in active, **d7_opts),
    )
