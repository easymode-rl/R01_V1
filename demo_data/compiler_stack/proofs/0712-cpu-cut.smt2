; benchmark generated from python API
(set-info :status unknown)
(declare-fun return_payload () (_ BitVec 16))
(assert
 (let (($x62 (not false)))
(let (($x631 ((_ at-least 3) true true $x62)))
(let (($x329 ((_ at-least 1) $x631)))
(let (($x432 ((_ at-least 2) true $x329)))
(let (($x833 (and $x631 $x62 $x432 $x62 true true)))
(and $x833 (or $x62 (and (distinct (_ bv0 16) return_payload) true)) (and (distinct return_payload (_ bv0 16)) true))))))))
(check-sat)
