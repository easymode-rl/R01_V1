; benchmark generated from python API
(set-info :status unknown)
(declare-fun initial_return_seen () Bool)
(declare-fun initial_cursor () Int)
(declare-fun initial_depth () Int)
(assert
 (let (($x226 (or (< initial_depth 0) (< initial_cursor 0) initial_return_seen)))
(let (($x427 (= initial_cursor 0)))
(let (($x182 (= initial_depth 0)))
(and $x182 $x427 (= initial_return_seen false) $x226)))))
(check-sat)
