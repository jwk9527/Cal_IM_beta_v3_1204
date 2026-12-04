# CITI 2019 股票组合压力保证金

所有金额换算为组合计价币种。记 $V_i$ 为头寸 $i$ 的绝对市场名义金额，$G=\sum_i V_i>0$ 为组合 GMV。记 $[x]_+=\max(x,0)$。

## 1. 组合基础保证金（Portfolio Base Margin）

$$
M_{\mathrm{base}}=m(r)\,\max\{M_{\mathrm{market}},M_{\min},M_{\mathrm{conc}}\}.
$$

### 1.1 市场冲击（Market Shock）

对于线性股票敞口，记 $B_c$ 和 $S_c$ 分别为国家组 $c$ 的多头总额和空头绝对总额。$C_{\mathrm{DM}}$ 和 $C_{\mathrm{EM}}$ 分别为发达和新兴市场的国家组集合。每条公式中，第一项对应下跌情景，第二项对应上涨情景。亏损全额计入，盈利按 Gains Factor 折算后抵扣。

**发达市场（Developed Markets）。** 价格冲击为 $\pm25\%$，Gains Factor 为 $50\%$。

$$
M_{\mathrm{DM}}=0.25\,\max\!\left\{
\sum_{c\in C_{\mathrm{DM}}}(B_c-0.50S_c),
\quad
\sum_{c\in C_{\mathrm{DM}}}(S_c-0.50B_c)
\right\}.
$$

**新兴市场（Emerging Markets）。** 价格冲击为 $\pm31.25\%$，Gains Factor 为 $25\%$。

$$
M_{\mathrm{EM}}=0.3125\,\max\!\left\{
\sum_{c\in C_{\mathrm{EM}}}(B_c-0.25S_c),
\quad
\sum_{c\in C_{\mathrm{EM}}}(S_c-0.25B_c)
\right\}.
$$

$$
M_{\mathrm{market}}=M_{\mathrm{DM}}+M_{\mathrm{EM}}.
$$

上式沿用同一市场组内先汇总同向情景、再取较大损失的口径。原图说明多空抵扣在国家组内进行。若报价口径要求国家组抵扣后剩余的盈利不得跨组结转，则在汇总前对各国的情景损失取正部，例如把 $(B_c-0.50S_c)$ 写成 $[B_c-0.50S_c]_+$。原图未明确国家组层面的零下限。

### 1.2 最低保证金（Minimum Margin）

记 $G_{\mathrm{DM}}$、$G_{\mathrm{EM}}$ 为各市场组的 GMV。

$$
M_{\min}=0.125\,G_{\mathrm{DM}}+0.188\,G_{\mathrm{EM}}.
$$

### 1.3 集中度冲击（Concentration Shock）

在发达和新兴市场的全部头寸中，选取绝对金额最大的单一持仓，施加 $\pm50\%$ 的价格冲击。对于线性敞口，多头取下跌情景，空头取上涨情景。

$$
M_{\mathrm{conc}}=0.50\,\max_i V_i.
$$

### 1.4 市值乘数（Market Cap Multiplier）

记 $\mathcal S$ 为微盘股及小盘股头寸的集合。以其头寸金额占组合 GMV 的比例 $r$ 选取乘数。

$$
r=\frac{\sum_{i\in\mathcal S}V_i}{G},
\qquad
m(r)=
\begin{cases}
1.000, & 0\le r<0.25,\\
1.125, & 0.25<r<0.50,\\
1.250, & 0.50<r<0.75,\\
1.500, & 0.75<r\le1.
\end{cases}
$$

原表相邻档位共用 $25\%$、$50\%$ 和 $75\%$ 三个端点。公式暂留这三个端点，待确认归档口径。

| 市场 | 小盘股市值分界线参考值 |
| --- | ---: |
| 美股 | 80 亿 USD |
| 港股 | 100 亿 HKD |
| A 股 | 200 亿 CNY |

表中是补充的公司市值参考值。$r$ 衡量这些公司对应的头寸金额占组合 GMV 的比例。

## 2. 附加保证金（Add-ons）

### 2.1 流动性附加保证金（Liquidity Add-on）

记 $Q_i$ 为绝对持仓股数，$\mathrm{ADTV}_{90,i}$ 为过去 90 日的平均日成交股数，$d_i=Q_i/\mathrm{ADTV}_{90,i}$ 为持仓对应的成交量天数。按原图算例，$0.5<d_i<5$ 时，对超过半天成交量的部分计费。

$$
A_{\mathrm{liq},i}=
\begin{cases}
0, & 0\le d_i\le0.5,\\[2pt]
\underbrace{0.04(d_i-0.5)}_{\text{适用费率}}
\times
\underbrace{V_i\,\dfrac{d_i-0.5}{d_i}}_{\text{超过半天的名义金额}},
& 0.5<d_i<5.
\end{cases}
$$

原表同时列出「0.5–5 天」和「5 天及以上」，后者费率为 $100\%$。恰好 5 天适用哪一档，以及 $100\%$ 乘以哪部分金额，需确认报价口径。

原图算例中，$V_i=1{,}000$ 万美元，$d_i=100/50=2$。超过半天的部分为 $750$ 万美元，适用费率为 $6\%$，附加保证金为 $45$ 万美元。

### 2.2 单一头寸集中度附加保证金（Position Concentration Add-on）

令 $p_i=V_i/G$。用 $T(x;a,b)=[\min(x,b)-a]_+$ 表示占比 $x$ 落在区间 $a$ 至 $b$ 内的部分。

$$
\begin{aligned}
A_{\mathrm{pos},i}=G\big[
&0.10\,T(p_i;0.05,0.15)+0.20\,T(p_i;0.15,0.30)\\
&+0.30\,T(p_i;0.30,0.50)+1.00\,T(p_i;0.50,1.00)
\big].
\end{aligned}
$$

前 $5\%$ 的费率为零。原图算例中，$G=1$ 亿美元，$V_i=1{,}000$ 万美元，附加保证金为 $G\times(10\%-5\%)\times10\%=50$ 万美元。

### 2.3 行业集中度附加保证金（Sector Concentration Add-on）

记 $N_k$ 为行业 $k$ 按适用口径汇总的市场名义金额，$p_k=N_k/G$。

$$
A_{\mathrm{sector},k}
=G\big[0.10\,T(p_k;0.25,0.50)+0.15\,T(p_k;0.50,1.00)\big].
$$

前 $25\%$ 的费率为零。原图算例中，$G=1$ 亿美元，$N_k=3{,}000$ 万美元，附加保证金为 $G\times(30\%-25\%)\times10\%=50$ 万美元。

原图明确分母为组合总额。行业分类层级和行业分子采用总额还是多空净额，需按报价口径确认。

### 2.4 波动率附加保证金（Volatility Add-on）

记 $\sigma_{90,i}$ 为头寸 $i$ 的 90 日历史波动率，$V_i^{\mathrm{MV}}$ 为头寸绝对市值。

$$
A_{\mathrm{vol},i}=0.50\,[\sigma_{90,i}-0.80]_+\,V_i^{\mathrm{MV}}.
$$

原图算例中，$\sigma_{90,i}=90\%$，头寸金额为 $1{,}000$ 万美元，附加保证金为 $50$ 万美元。

## 3. 组合保证金汇总

若四项附加保证金均在基础保证金之外独立相加，则试算公式为

$$
M_{\mathrm{total}}
=
M_{\mathrm{base}}
+
\sum_i\left(A_{\mathrm{liq},i}+A_{\mathrm{pos},i}+A_{\mathrm{vol},i}\right)
+
\sum_k A_{\mathrm{sector},k}.
$$

原图分别展示基础保证金与附加保证金。上式采用独立加总的试算口径。
