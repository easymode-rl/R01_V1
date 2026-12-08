; benchmark generated from python API
(set-info :status unknown)
(declare-fun assignment_value () (_ BitVec 16))
(declare-fun variable_address () (_ BitVec 16))
(declare-fun ram () (Array (_ BitVec 16) (_ BitVec 16)))
(assert
 (let ((?x286 (store ram variable_address assignment_value)))
(let ((?x278 (select ?x286 variable_address)))
(and (bvult variable_address (_ bv8 16)) (and (distinct ?x278 assignment_value) true)))))
(check-sat)
