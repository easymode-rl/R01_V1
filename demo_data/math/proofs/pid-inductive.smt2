(declare-fun second_meas () (_ BitVec 8))
(declare-fun second_setpoint () (_ BitVec 8))
(declare-fun second_reset () Bool)
(declare-fun meas () (_ BitVec 8))
(declare-fun setpoint () (_ BitVec 8))
(declare-fun rst () Bool)
(declare-fun integral () (_ BitVec 8))
(declare-fun previous () (_ BitVec 9))
(assert (let ((a!1 (distinct ((_ sign_extend 11)
                       (bvsub ((_ sign_extend 1) setpoint)
                              ((_ sign_extend 1) meas)))
                     (bvsub ((_ sign_extend 12) setpoint)
                            ((_ sign_extend 12) meas))))
      (a!2 (bvadd ((_ sign_extend 2) integral)
                  ((_ sign_extend 1)
                    (bvsub ((_ sign_extend 1) setpoint)
                           ((_ sign_extend 1) meas)))))
      (a!5 (bvsgt #xfff80
                  (bvadd ((_ sign_extend 12) integral)
                         (bvsub ((_ sign_extend 12) setpoint)
                                ((_ sign_extend 12) meas)))))
      (a!6 (bvslt #x0007f
                  (bvadd ((_ sign_extend 12) integral)
                         (bvsub ((_ sign_extend 12) setpoint)
                                ((_ sign_extend 12) meas)))))
      (a!8 (bvsub ((_ sign_extend 1)
                    (bvsub ((_ sign_extend 1) setpoint)
                           ((_ sign_extend 1) meas)))
                  ((_ sign_extend 1) previous)))
      (a!9 (ite rst
                #x00000
                (bvsub (bvsub ((_ sign_extend 12) setpoint)
                              ((_ sign_extend 12) meas))
                       ((_ sign_extend 11) previous))))
      (a!10 (bvshl ((_ sign_extend 7)
                     (bvsub ((_ sign_extend 1) setpoint)
                            ((_ sign_extend 1) meas)))
                   #x0003))
      (a!13 ((_ sign_extend 11)
              (ite rst
                   #b000000000
                   (bvsub ((_ sign_extend 1) setpoint) ((_ sign_extend 1) meas)))))
      (a!15 (distinct ((_ sign_extend 11)
                        (bvsub ((_ sign_extend 1) second_setpoint)
                               ((_ sign_extend 1) second_meas)))
                      (bvsub ((_ sign_extend 12) second_setpoint)
                             ((_ sign_extend 12) second_meas))))
      (a!23 ((_ sign_extend 1)
              (ite rst
                   #b000000000
                   (bvsub ((_ sign_extend 1) setpoint) ((_ sign_extend 1) meas)))))
      (a!25 ((_ extract 8 0)
              (ite rst
                   #x00000
                   (bvsub ((_ sign_extend 12) setpoint)
                          ((_ sign_extend 12) meas)))))
      (a!27 (bvshl ((_ sign_extend 7)
                     (bvsub ((_ sign_extend 1) second_setpoint)
                            ((_ sign_extend 1) second_meas)))
                   #x0003))
      (a!30 ((_ sign_extend 11)
              (ite second_reset
                   #b000000000
                   (bvsub ((_ sign_extend 1) second_setpoint)
                          ((_ sign_extend 1) second_meas))))))
(let ((a!3 (ite (bvsgt #b00000000000
                       (bvsub #b00001111111 ((_ sign_extend 1) a!2)))
                #x7f
                ((_ extract 7 0) a!2)))
      (a!7 (ite a!6
                #x0007f
                (bvadd ((_ sign_extend 12) integral)
                       (bvsub ((_ sign_extend 12) setpoint)
                              ((_ sign_extend 12) meas)))))
      (a!14 (distinct a!13
                      (ite rst
                           #x00000
                           (bvsub ((_ sign_extend 12) setpoint)
                                  ((_ sign_extend 12) meas)))))
      (a!24 (bvsub ((_ sign_extend 1)
                     (bvsub ((_ sign_extend 1) second_setpoint)
                            ((_ sign_extend 1) second_meas)))
                   a!23))
      (a!26 (ite second_reset
                 #x00000
                 (bvsub (bvsub ((_ sign_extend 12) second_setpoint)
                               ((_ sign_extend 12) second_meas))
                        ((_ sign_extend 11) a!25))))
      (a!31 (distinct a!30
                      (ite second_reset
                           #x00000
                           (bvsub ((_ sign_extend 12) second_setpoint)
                                  ((_ sign_extend 12) second_meas))))))
(let ((a!4 (ite (bvsgt #b00000000000
                       (bvsub ((_ sign_extend 1) a!2) #b11110000000))
                #x80
                a!3))
      (a!12 (bvadd (bvmul #x00008
                          (bvsub ((_ sign_extend 12) setpoint)
                                 ((_ sign_extend 12) meas)))
                   (bvmul #x00001 (ite rst #x00000 (ite a!5 #xfff80 a!7)))
                   (bvmul #x00020 a!9)))
      (a!19 ((_ sign_extend 12)
              ((_ extract 7 0) (ite rst #x00000 (ite a!5 #xfff80 a!7))))))
(let ((a!11 (bvadd a!10
                   ((_ sign_extend 8) (ite rst #x00 a!4))
                   (bvshl ((_ sign_extend 6) (ite rst #b0000000000 a!8)) #x0005)))
      (a!16 (bvadd ((_ sign_extend 2) (ite rst #x00 a!4))
                   ((_ sign_extend 1)
                     (bvsub ((_ sign_extend 1) second_setpoint)
                            ((_ sign_extend 1) second_meas)))))
      (a!20 (bvsgt #xfff80
                   (bvadd a!19
                          (bvsub ((_ sign_extend 12) second_setpoint)
                                 ((_ sign_extend 12) second_meas)))))
      (a!21 (bvslt #x0007f
                   (bvadd a!19
                          (bvsub ((_ sign_extend 12) second_setpoint)
                                 ((_ sign_extend 12) second_meas))))))
(let ((a!17 (ite (bvsgt #b00000000000
                        (bvsub #b00001111111 ((_ sign_extend 1) a!16)))
                 #x7f
                 ((_ extract 7 0) a!16)))
      (a!22 (ite a!21
                 #x0007f
                 (bvadd a!19
                        (bvsub ((_ sign_extend 12) second_setpoint)
                               ((_ sign_extend 12) second_meas))))))
(let ((a!18 (ite (bvsgt #b00000000000
                        (bvsub ((_ sign_extend 1) a!16) #b11110000000))
                 #x80
                 a!17))
      (a!29 (bvadd (bvmul #x00008
                          (bvsub ((_ sign_extend 12) second_setpoint)
                                 ((_ sign_extend 12) second_meas)))
                   (bvmul #x00001
                          (ite second_reset #x00000 (ite a!20 #xfff80 a!22)))
                   (bvmul #x00020 a!26))))
(let ((a!28 (bvadd a!27
                   ((_ sign_extend 8) (ite second_reset #x00 a!18))
                   (bvshl ((_ sign_extend 6)
                            (ite second_reset #b0000000000 a!24))
                          #x0005))))
  (or a!1
      (distinct ((_ sign_extend 12) (ite rst #x00 a!4))
                (ite rst #x00000 (ite a!5 #xfff80 a!7)))
      (distinct ((_ sign_extend 10) (ite rst #b0000000000 a!8)) a!9)
      (distinct ((_ sign_extend 4) a!11) a!12)
      a!14
      a!15
      (distinct ((_ sign_extend 12) (ite second_reset #x00 a!18))
                (ite second_reset #x00000 (ite a!20 #xfff80 a!22)))
      (distinct ((_ sign_extend 10) (ite second_reset #b0000000000 a!24)) a!26)
      (distinct ((_ sign_extend 4) a!28) a!29)
      a!31)))))))))
(check-sat)
