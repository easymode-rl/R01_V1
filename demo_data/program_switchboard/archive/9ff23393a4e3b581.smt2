; benchmark generated from python API
(set-info :status unknown)
(declare-fun operand_a () (_ BitVec 16))
(assert
 (and (distinct (bvuge operand_a (_ bv64 16)) (and (distinct ((_ extract 15 6) operand_a) (_ bv0 10)) true)) true))
(check-sat)
