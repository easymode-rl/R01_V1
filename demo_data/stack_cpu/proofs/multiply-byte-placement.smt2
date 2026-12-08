; benchmark generated from python API
(set-info :status unknown)
(declare-fun unsigned_word () (_ BitVec 16))
(assert
 (let ((?x123 (bvadd ((_ zero_extend 8) ((_ extract 7 0) unsigned_word)) (bvmul (_ bv256 16) ((_ zero_extend 8) ((_ extract 15 8) unsigned_word))))))
(and (distinct ?x123 unsigned_word) true)))
(check-sat)
