; benchmark generated from python API
(set-info :status unknown)
(declare-fun pending_input () Int)
(declare-fun initial_depth () Int)
(declare-fun private_memory () Int)
(assert
 (let (($x344 (or (and (distinct private_memory 0) true) (and (distinct initial_depth 0) true) (< pending_input 0))))
(let (($x450 (>= pending_input 0)))
(let (($x252 (= initial_depth 0)))
(let (($x207 (= private_memory 0)))
(and $x207 $x252 $x450 $x344))))))
(check-sat)
