; benchmark generated from python API
(set-info :status unknown)
(declare-fun unwind_b () (_ BitVec 16))
(declare-fun unwind_a () (_ BitVec 16))
(assert
 (let (($x1150 (bvuge (bvadd (bvsub unwind_a unwind_b) unwind_b) (bvadd unwind_a unwind_b))))
(let (($x1953 (or (= (bvsub unwind_a unwind_b) (_ bv0 16)) (bvugt (bvsub unwind_a unwind_b) (_ bv126 16)) $x1150)))
(and (bvugt unwind_a unwind_b) (and (distinct unwind_b (_ bv0 16)) true) (bvule unwind_a (_ bv126 16)) (bvule unwind_b (_ bv126 16)) $x1953))))
(check-sat)
