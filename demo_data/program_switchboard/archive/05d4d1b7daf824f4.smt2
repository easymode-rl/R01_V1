; benchmark generated from python API
(set-info :status unknown)
(declare-fun operand_a () (_ BitVec 16))
(assert
 (and (distinct (bvuge operand_a (_ bv32 16)) (and (distinct ((_ extract 15 5) operand_a) (_ bv0 11)) true)) true))
(check-sat)
