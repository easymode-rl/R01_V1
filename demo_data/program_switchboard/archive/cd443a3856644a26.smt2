; benchmark generated from python API
(set-info :status unknown)
(declare-fun operand_b () (_ BitVec 16))
(declare-fun operand_a () (_ BitVec 16))
(assert
 (let (($x362 (not (xor (xor false false) (bvult operand_a operand_b)))))
(and (distinct $x362 (bvuge operand_a operand_b)) true)))
(check-sat)
