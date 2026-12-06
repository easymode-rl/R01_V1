; benchmark generated from python API
(set-info :status unknown)
(declare-fun gate_v () Bool)
(declare-fun gate_u () Bool)
(assert
 (and (distinct (and gate_v gate_u) (and gate_u gate_v)) true))
(check-sat)
