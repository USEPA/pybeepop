Pesticide residue file must be a .csv or comma delimited .txt file of pesticide residues in pollen/nectar.
Each row should specify Date(MM/DD/YYYY), Concentration in nectar (g A.I. / g), Concentration in pollen (g A.I. / g).
Values can be specified in scientific notation, e.g. "9.00E-08".

The first row may be a header. Blank lines and lines starting with '#' are ignored.
Every other row must have a valid date and both concentrations. If any row is invalid,
the file is rejected and previously loaded residue data is unchanged.
Days that are not listed have no residues.
