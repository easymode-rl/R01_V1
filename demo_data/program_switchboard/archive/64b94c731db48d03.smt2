; benchmark generated from python API
(set-info :status unknown)
(declare-fun y () (_ BitVec 16))
(declare-fun acc () (_ BitVec 16))
(assert
 (and (distinct (not (xor (xor false false) (bvult acc y))) (bvuge acc y)) true))
(check-sat)
