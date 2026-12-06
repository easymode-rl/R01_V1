; benchmark generated from python API
(set-info :status unknown)
(declare-fun euclid_b () (_ BitVec 16))
(declare-fun euclid_a () (_ BitVec 16))
(assert
 (let (($x238 (bvuge (bvadd (bvsub euclid_a euclid_b) euclid_b) (bvadd euclid_a euclid_b))))
(let (($x219 (or (= (bvsub euclid_a euclid_b) (_ bv0 16)) (bvugt (bvsub euclid_a euclid_b) (_ bv255 16)) $x238)))
(let (($x237 (and (bvugt euclid_a euclid_b) (bvugt euclid_b (_ bv0 16)) (bvule euclid_a (_ bv255 16)) (bvule euclid_b (_ bv255 16)))))
(and $x237 $x219)))))
(check-sat)
