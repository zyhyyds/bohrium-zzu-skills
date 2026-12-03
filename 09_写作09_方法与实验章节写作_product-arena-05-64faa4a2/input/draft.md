We train the model on 1.2M documents for 3 epochs with a batch size of 256 and learning rate 3e-4.
We use AdamW with weight decay 0.01 and a cosine schedule. Evaluation uses nDCG@10 on three datasets.
All experiments run on 8 A100 GPUs. We do not report random seeds or confidence intervals.
