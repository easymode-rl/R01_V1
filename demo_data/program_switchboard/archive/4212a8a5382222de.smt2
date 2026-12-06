; benchmark generated from python API
(set-info :status unknown)
(declare-fun rhs_quotient () Real)
(declare-fun lhs_quotient () Real)
(declare-fun divisor () Real)
(assert
 (let (($x10 (and (distinct (+ (* divisor lhs_quotient) (* divisor rhs_quotient)) (* divisor (+ lhs_quotient rhs_quotient))) true)))
(let (($x287 (and (distinct (- (* divisor lhs_quotient) (* divisor rhs_quotient)) (* divisor (- lhs_quotient rhs_quotient))) true)))
(or $x287 $x10))))
(check-sat)
