; benchmark generated from python API
(set-info :status unknown)
(declare-fun b_high () (_ BitVec 16))
(declare-fun a_low () (_ BitVec 16))
(declare-fun b_low () (_ BitVec 16))
(declare-fun a_high () (_ BitVec 16))
(assert
 (let ((?x110 (bvadd (bvmul a_low b_low) (bvmul (_ bv256 16) (bvadd (bvmul a_high b_low) (bvmul a_low b_high))))))
(let ((?x113 (bvadd b_low (bvmul (_ bv256 16) b_high))))
(let ((?x158 (bvadd a_low (bvmul (_ bv256 16) a_high))))
(and (distinct (bvmul ?x158 ?x113) ?x110) true)))))
(check-sat-using (then (using-params simplify :som true) smt))
