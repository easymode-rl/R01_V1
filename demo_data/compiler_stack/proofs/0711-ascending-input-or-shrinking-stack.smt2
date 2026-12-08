; benchmark generated from python API
(set-info :status unknown)
(declare-fun operator_delta () Int)
(declare-fun initial_depth () Int)
(declare-fun consumed_input () Int)
(declare-fun pending_input () Int)
(assert
 (let ((?x247 (+ (+ (* 2 (- pending_input consumed_input)) initial_depth) operator_delta)))
(let (($x249 (or (>= ?x247 (+ (* 2 pending_input) initial_depth)) (< ?x247 0))))
(let (($x209 (and (= consumed_input 1) (>= operator_delta (- 1)) (<= operator_delta 1))))
(let (($x311 (or $x209 (and (= consumed_input 0) (= operator_delta (- 1))))))
(let (($x296 (>= initial_depth 0)))
(and (>= pending_input consumed_input) (>= (+ initial_depth operator_delta) 0) $x296 $x311 $x249)))))))
(check-sat)
