(declare-fun before () (_ BitVec 3))
(declare-fun reset () Bool)
(declare-fun y () Bool)
(declare-fun x () Bool)
(assert (or (= #b000 before) (= #b001 before) (= #b011 before) (= #b010 before)))
(assert (let ((a!1 ((_ pbge 6 1 2 3 2 1)
             (not x)
             y
             (not reset)
             (= ((_ extract 1 1) before) #b1)
             (= ((_ extract 2 2) before) #b1)))
      (a!2 ((_ pbge 4 2 2 2 1 1)
             x
             (not y)
             reset
             (not (= ((_ extract 1 1) before) #b1))
             (not (= ((_ extract 2 2) before) #b1))))
      (a!4 (and (not (= ((_ extract 1 1) before) #b1))
                (not (= ((_ extract 2 2) before) #b1)))))
(let ((a!3 ((_ pbge 13 4 2 5 1 2 1 2 4)
             x
             (not y)
             (not reset)
             (not (= ((_ extract 0 0) before) #b1))
             (not (= ((_ extract 1 1) before) #b1))
             (= ((_ extract 2 2) before) #b1)
             a!1
             (not a!2)))
      (a!6 ((_ pbge 8 1 1 2 2 1 4 2)
             y
             (not reset)
             (= ((_ extract 0 0) before) #b1)
             (not (= ((_ extract 1 1) before) #b1))
             (not (= ((_ extract 2 2) before) #b1))
             a!1
             (not a!2)))
      (a!7 (or (not (= ((_ extract 0 0) before) #b1)) (not a!2)))
      (a!9 (or (and (not x) (or y (not a!4))) (and y (not a!4)))))
(let ((a!5 (distinct a!3 (and (not reset) (xor x y (not a!4)))))
      (a!8 (and x
                y
                (not reset)
                (= ((_ extract 1 1) before) #b1)
                (not (= ((_ extract 2 2) before) #b1))
                (not a!1)
                a!7)))
(let ((a!10 (distinct (not (and (not a!6) (not a!8))) (and (not reset) a!9)))
      (a!11 (concat (concat (ite a!8 #b1 #b0) (ite a!6 #b1 #b0))
                    (ite a!3 #b1 #b0))))
  (or a!5
      a!10
      (not (or (= #b000 a!11) (= #b001 a!11) (= #b011 a!11) (= #b010 a!11)))
      (and (= before #b000) (not a!4))))))))
(check-sat)
