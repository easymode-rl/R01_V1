(declare-fun p1 () Bool)
(declare-fun p0 () Bool)
(assert (distinct (and p0 p1) (and p0 p1)))
(check-sat)
