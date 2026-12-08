; benchmark generated from python API
(set-info :status unknown)
(assert
 (let (($x62 (not false)))
(let (($x631 ((_ at-least 3) true true $x62)))
(let (($x329 ((_ at-least 1) $x631)))
(let (($x432 ((_ at-least 2) true $x329)))
(let (($x833 (and $x631 $x62 $x432 $x62 true true)))
(not $x833)))))))
(check-sat)
