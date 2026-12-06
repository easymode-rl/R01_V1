; benchmark generated from python API
(set-info :status unknown)
(declare-fun factor_b () Real)
(declare-fun factor_a () Real)
(declare-fun common_divisor () Real)
(assert
 (let (($x384 (and (distinct (+ (* common_divisor factor_a) (* common_divisor factor_b)) (* common_divisor (+ factor_a factor_b))) true)))
(let (($x289 (and (distinct (- (* common_divisor factor_a) (* common_divisor factor_b)) (* common_divisor (- factor_a factor_b))) true)))
(or $x289 $x384))))
(check-sat)
