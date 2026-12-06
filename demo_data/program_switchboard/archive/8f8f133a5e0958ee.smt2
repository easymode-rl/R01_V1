; benchmark generated from python API
(set-info :status unknown)
(declare-fun saw_step () (_ BitVec 16))
(declare-fun saw_crest () (_ BitVec 16))
(assert
 (let (($x100 (bvult (bvsub (bvsub saw_crest saw_step) (bvmul (_ bv15 16) saw_step)) (_ bv32 16))))
(let (($x3277 (bvule saw_step (_ bv63 16))))
(let (($x268 (bvuge saw_crest (_ bv32 16))))
(and $x268 (bvult saw_crest saw_step) $x3277 $x100)))))
(check-sat)
