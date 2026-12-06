; benchmark generated from python API
(set-info :status unknown)
(declare-fun operand_a () (_ BitVec 16))
(assert
 (and (distinct (bvuge operand_a (_ bv128 16)) (and (distinct ((_ extract 15 7) operand_a) (_ bv0 9)) true)) true))
(check-sat)
