Large language models have become essential tools. However, their inference cost remains high [1].
Prior work studies tensor parallelism [2] and pipeline parallelism [3]. However, few studies isolate
the effect of batch size on communication overhead. We propose a unified analytical model that
predicts latency within 8% error. Our contributions are: (1) a cost model for TP/PP/HB, and
(2) an empirical validation on 8 A100 GPUs.
