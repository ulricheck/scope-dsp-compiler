	!! GNU CC rel3.3.4 21k/SHARC 3.3.4
	!!  -O2 -fdefer-pop -fcse-follow-jumps -fcse-skip-blocks
	!!  -fexpensive-optimizations -fthread-jumps -fstrength-reduce -fpeephole
	!!  -fforce-mem -ffunction-cse -finline -fcaller-saves -fdelayed-branch
	!!  -frerun-cse-after-loop -fschedule-insns -fschedule-insns2 -fcommon
	!!  -fgnu-linker -mxrtrts -mxregparm -mxdmstack

!		Analog Devices ADSP210x0
.segment /pm seg_pmco; .file "k.i"; .endseg;
.segment /dm seg_dmda;
.gcc_compiled;
.endseg;
.segment /pm seg_pmco;

.global	_fmul;
_fmul:
!	FUNCTION PROLOGUE: fmul
!	rtrts protocol, params in registers, DM stack, doubles are floats
	.def end_prologue;	.val	.;	.scl	109;	.endef;
	f0=f4*f8;
!	FUNCTION EPILOGUE: 
	i12=dm(-1,i6);
	jump (m14,i12) (DB);!.return
	i7=i6;
	i6=dm(0,i6);
.global	_madd;
_madd:
!	FUNCTION PROLOGUE: madd
!	rtrts protocol, params in registers, DM stack, doubles are floats
	.def end_prologue;	.val	.;	.scl	109;	.endef;
	f8=f4*f8;
	f0=f8+f12;
!	FUNCTION EPILOGUE: 
	i12=dm(-1,i6);
	jump (m14,i12) (DB);!.return
	i7=i6;
	i6=dm(0,i6);
.global	_gain_block;
_gain_block:
!	FUNCTION PROLOGUE: gain_block
!	rtrts protocol, params in registers, DM stack, doubles are floats
	modify(i7,-2);
!	saving registers: 
	dm(-2,i6)=r5;
	r2=i0;
	dm(-3,i6)=r2;
	.def end_prologue;	.val	.;	.scl	109;	.endef;
	r2=pass r4,r4=dm(1,i6);   !move	 
	r4=pass r4;
	if le jump (pc, _L$5) (DB);
	f5=f12;
	nop;
	i0=r2;
	i4=r8;
_L$7:
	lcntr = r4,  do _L$5-1 until lce;
	f2=dm(i4,m6);
	f2=f2*f5;
	dm(i0,m6)=f2;
_L$8:
_L$5:
!	FUNCTION EPILOGUE: 
	i12=dm(-1,i6);
	r5=dm(-2,i6);
	i0=dm(-3,i6);
	jump (m14,i12) (DB);!.return
	i7=i6;
	i6=dm(0,i6);
.endseg;
