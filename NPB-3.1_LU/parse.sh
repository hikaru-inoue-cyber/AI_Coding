#!/bin/sh

FILE=`ls *.f`

for i in $FILE;do
  BASENAME=${i%.*}
  python3 ../fortran_gpu_analyzer.py ${BASENAME}.f > ${BASENAME}_analysis.json
done
