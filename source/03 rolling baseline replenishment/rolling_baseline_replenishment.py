"""
Mở rộng 2 (CLO3): Kiểm chứng Mô hình Dự báo Tinh gọn (Rolling 2-Week Baseline)
và Hoạch định Lượng hàng Cần nhập Chu kỳ 2 Tuần tới
Đề tài: Phân tích hiệu quả kinh doanh và tối ưu tồn kho chuỗi bán lẻ Maven Toys.

Quy trình gồm 2 phần gắn kết:
1. Kiểm định ngược (Backtesting) trên 17 tuần cuối: So sánh sai số WAPE (%) giữa phương pháp
   Rolling 2-Week Baseline với Rolling 4-Week và mô hình Ridge Regression nhằm chọn
   phương pháp dự báo tối ưu theo nguyên lý tinh gọn.
2. Hoạch định nhập hàng chu kỳ 2 tuần tới (14 ngày): Dùng doanh số 2 tuần cuối cùng
   (17/09/2023 - 30/09/2023) làm nhu cầu dự báo cho 1,593 cặp Cửa hàng - Sản phẩm, đối chiếu
   với Stock_On_Hand để tính Lượng hàng đề xuất nhập (Suggested_Order_Qty) và Ngân sách vốn,
   kết hợp phân loại ưu tiên theo Ma trận ABC-XYZ từ Mở rộng 1.
"""

from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

HORIZON_WEEKS = 2


def find_project_root() -> Path:
    """Tìm thư mục gốc dự án chứa thư mục data/raw/csv."""
    current = Path(__file__).resolve()
    for parent in [current.parent, *current.parents]:
        if (parent / "data" / "raw" / "csv").exists():
            return parent
    raise FileNotFoundError("Không tìm thấy thư mục data/raw/csv trong cây thư mục dự án.")


def load_raw_tables(raw_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Nạp 4 bảng CSV gốc và làm sạch ký tự tiền tệ."""
    sales = pd.read_csv(raw_dir / "sales.csv")
    products = pd.read_csv(raw_dir / "products.csv")
    stores = pd.read_csv(raw_dir / "stores.csv")
    inventory = pd.read_csv(raw_dir / "inventory.csv")

    for col in ("Product_Cost", "Product_Price"):
        products[col] = (
            products[col].astype(str).str.replace("$", "", regex=False).str.strip().astype(float)
        )
    sales["Date"] = pd.to_datetime(sales["Date"])
    return sales, products, stores, inventory


def run_backtesting_benchmark(sales: pd.DataFrame, products: pd.DataFrame, stores: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Chạy kiểm định ngược trên 17 tuần cuối so sánh Rolling 2w, Rolling 4w và Ridge Regression."""
    df_s = sales.merge(products[["Product_ID", "Product_Category", "Product_Price"]], on="Product_ID", how="left")
    df_s = df_s.merge(stores[["Store_ID", "Store_Location"]], on="Store_ID", how="left")
    df_s["Revenue"] = df_s["Units"] * df_s["Product_Price"]

    df_s["Week_Start"] = df_s["Date"] - pd.to_timedelta(df_s["Date"].dt.dayofweek, unit="D")
    day_counts = df_s.groupby("Week_Start")["Date"].nunique()
    full_weeks = sorted(day_counts[day_counts == 7].index)

    locations = sorted(stores["Store_Location"].unique())
    categories = sorted(products["Product_Category"].unique())
    full_index = pd.MultiIndex.from_product(
        [full_weeks, locations, categories], names=["Week_Start", "Store_Location", "Product_Category"]
    )

    weekly = (
        df_s[df_s["Week_Start"].isin(full_weeks)]
        .groupby(["Week_Start", "Store_Location", "Product_Category"])[["Units", "Revenue"]]
        .sum()
        .reindex(full_index, fill_value=0)
        .reset_index()
    )
    weekly["Avg_Price"] = np.where(weekly["Units"] > 0, weekly["Revenue"] / weekly["Units"], np.nan)
    weekly["Avg_Price"] = weekly.groupby(["Store_Location", "Product_Category"])["Avg_Price"].ffill().bfill()

    df = weekly.sort_values(["Product_Category", "Store_Location", "Week_Start"]).copy()
    df["WeekOfYear"] = df["Week_Start"].dt.isocalendar().week.astype(int)
    df["Month"] = df["Week_Start"].dt.month
    df["Quarter"] = df["Week_Start"].dt.quarter

    grp_cols = ["Product_Category", "Store_Location"]
    grp_u = df.groupby(grp_cols)["Units"]

    df["Lag_2w"] = grp_u.shift(HORIZON_WEEKS)
    df["Lag_3w"] = grp_u.shift(HORIZON_WEEKS + 1)
    df["Lag_4w"] = grp_u.shift(HORIZON_WEEKS + 2)
    df["Lag_8w"] = grp_u.shift(HORIZON_WEEKS + 6)

    shifted_u = grp_u.shift(HORIZON_WEEKS)
    df["Rolling_Mean_2w"] = shifted_u.groupby([df[c] for c in grp_cols]).transform(lambda s: s.rolling(2).mean())
    df["Rolling_Mean_4w"] = shifted_u.groupby([df[c] for c in grp_cols]).transform(lambda s: s.rolling(4).mean())
    df["Rolling_Std_4w"] = shifted_u.groupby([df[c] for c in grp_cols]).transform(lambda s: s.rolling(4).std())
    df["Momentum_2w_4w"] = df["Rolling_Mean_2w"] / np.maximum(df["Rolling_Mean_4w"], 1.0)
    df["Past_Avg_Price"] = df.groupby(grp_cols)["Avg_Price"].shift(HORIZON_WEEKS)

    df = df.dropna().reset_index(drop=True)
    df_enc = pd.get_dummies(df, columns=["Store_Location"], prefix="Loc", dtype=int)
    df_enc["Store_Location"] = df["Store_Location"]

    feat_cols = [
        "WeekOfYear", "Month", "Quarter",
        "Lag_2w", "Lag_3w", "Lag_4w", "Lag_8w",
        "Rolling_Mean_2w", "Rolling_Mean_4w", "Rolling_Std_4w",
        "Momentum_2w_4w", "Past_Avg_Price",
        *[c for c in df_enc.columns if c.startswith("Loc_")],
    ]

    unique_weeks = np.sort(df_enc["Week_Start"].unique())
    split_week = unique_weeks[int(len(unique_weeks) * 0.80)]

    preds_list = []
    for cat, sub in df_enc.groupby("Product_Category"):
        tr = sub[sub["Week_Start"] < split_week].copy()
        te = sub[sub["Week_Start"] >= split_week].copy()

        ridge = make_pipeline(StandardScaler(), Ridge(alpha=10.0))
        ridge.fit(tr[feat_cols], tr["Units"])
        te["Pred_Ridge"] = np.maximum(ridge.predict(te[feat_cols]), 0)
        preds_list.append(te)

    test_all = pd.concat(preds_list, ignore_index=True)

    def wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
        return float(np.sum(np.abs(y_true - y_pred)) / np.sum(y_true) * 100.0)

    rows = []
    for cat, sub in test_all.groupby("Product_Category"):
        w_agg = sub.groupby("Week_Start", as_index=False)[
            ["Units", "Rolling_Mean_2w", "Rolling_Mean_4w", "Pred_Ridge"]
        ].sum()
        rows.append(
            {
                "Product_Category": cat,
                "Rolling_2w_WAPE_%": wape(w_agg["Units"].values, w_agg["Rolling_Mean_2w"].values),
                "Rolling_4w_WAPE_%": wape(w_agg["Units"].values, w_agg["Rolling_Mean_4w"].values),
                "Ridge_WAPE_%": wape(w_agg["Units"].values, w_agg["Pred_Ridge"].values),
            }
        )

    tot_w = test_all.groupby("Week_Start", as_index=False)[
        ["Units", "Rolling_Mean_2w", "Rolling_Mean_4w", "Pred_Ridge"]
    ].sum()
    rows.append(
        {
            "Product_Category": "Toàn chuỗi",
            "Rolling_2w_WAPE_%": wape(tot_w["Units"].values, tot_w["Rolling_Mean_2w"].values),
            "Rolling_4w_WAPE_%": wape(tot_w["Units"].values, tot_w["Rolling_Mean_4w"].values),
            "Ridge_WAPE_%": wape(tot_w["Units"].values, tot_w["Pred_Ridge"].values),
        }
    )
    return pd.DataFrame(rows), test_all


def plot_rolling_2w_forecasts(test_all: pd.DataFrame, bt_df: pd.DataFrame, out_path: Path) -> None:
    """Vẽ biểu đồ Thực tế vs Dự báo cấp Tuần của Rolling 2-Week Baseline trên 17 tuần cuối."""
    plt.rcParams["font.sans-serif"] = "DejaVu Sans"
    cats = sorted(test_all["Product_Category"].unique())
    fig, axes = plt.subplots(3, 2, figsize=(14, 10.5), facecolor="white")
    axes = axes.flatten()

    for idx, cat in enumerate(cats):
        ax = axes[idx]
        sub = (
            test_all[test_all["Product_Category"] == cat]
            .groupby("Week_Start", as_index=False)[["Units", "Rolling_Mean_2w"]]
            .sum()
            .sort_values("Week_Start")
        )
        wape_val = bt_df.loc[bt_df["Product_Category"] == cat, "Rolling_2w_WAPE_%"].iloc[0]

        ax.plot(sub["Week_Start"], sub["Units"], marker="o", markersize=4, label="Thực tế (Tuần)", color="#1E3A8A", linewidth=1.8)
        ax.plot(
            sub["Week_Start"],
            sub["Rolling_Mean_2w"],
            marker="s",
            markersize=4,
            label="Dự báo Rolling 2w (H=2 tuần)",
            color="#059669",
            linewidth=1.8,
            linestyle="--",
        )
        ax.set_title(f"{cat} | WAPE = {wape_val:.2f}%", fontsize=10.5, fontweight="bold", color="#0F172A")
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.tick_params(axis="x", labelsize=8, rotation=18)
        if idx == 0:
            ax.legend(frameon=False, fontsize=9)

    axes[-1].axis("off")
    fig.suptitle(
        "Khả năng Dự báo Chu kỳ 2 Tuần tới của Phương pháp Rolling 2-Week Baseline (17 tuần kiểm thử)",
        fontsize=12.5,
        fontweight="bold",
        y=0.98,
        color="#0F172A",
    )
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    plt.savefig(out_path, dpi=300)
    plt.close(fig)


def build_replenishment_plan(
    sales: pd.DataFrame,
    products: pd.DataFrame,
    stores: pd.DataFrame,
    inventory: pd.DataFrame,
    abc_summary_path: Path,
) -> pd.DataFrame:
    """Dự báo nhu cầu 2 tuần tới từ 14 ngày cuối (17/09 - 30/09/2023) và tính lượng hàng cần nhập."""
    max_date = sales["Date"].max()
    start_2w = max_date - pd.Timedelta(days=13)

    recent_2w = (
        sales[sales["Date"] >= start_2w]
        .groupby(["Store_ID", "Product_ID"], as_index=False)["Units"]
        .sum()
        .rename(columns={"Units": "Forecast_2w_Units"})
    )

    plan = (
        inventory.merge(
            products[["Product_ID", "Product_Name", "Product_Category", "Product_Cost", "Product_Price"]],
            on="Product_ID",
            how="left",
        )
        .merge(stores[["Store_ID", "Store_Name", "Store_City", "Store_Location"]], on="Store_ID", how="left")
        .merge(recent_2w, on=["Store_ID", "Product_ID"], how="left")
    )

    if abc_summary_path.exists():
        abc_df = pd.read_csv(abc_summary_path)[["Product_ID", "ABC", "XYZ", "ABC_XYZ"]]
        plan = plan.merge(abc_df, on="Product_ID", how="left")
    else:
        plan["ABC"] = "Unknown"
        plan["ABC_XYZ"] = "Unknown"

    plan["Forecast_2w_Units"] = plan["Forecast_2w_Units"].fillna(0).astype(int)
    plan["Suggested_Order_Qty"] = np.maximum(0, plan["Forecast_2w_Units"] - plan["Stock_On_Hand"])
    plan["Order_Cost_USD"] = plan["Suggested_Order_Qty"] * plan["Product_Cost"]
    plan["Current_Inv_Value_USD"] = plan["Stock_On_Hand"] * plan["Product_Cost"]
    return plan


def plot_backtest_comparison(bt_df: pd.DataFrame, out_path: Path) -> None:
    """Vẽ biểu đồ đối chứng sai số WAPE (%) giữa Rolling 2w Baseline, Rolling 4w và Ridge Regression."""
    sub = bt_df[bt_df["Product_Category"] != "Toàn chuỗi"].copy()

    plt.rcParams["font.sans-serif"] = "DejaVu Sans"
    fig, ax = plt.subplots(figsize=(10.0, 5.0), facecolor="white")
    x = np.arange(len(sub))
    w = 0.25

    series = [
        ("Rolling_2w_WAPE_%", "Rolling 2w Baseline (6.38%)", "#1D4ED8"),
        ("Rolling_4w_WAPE_%", "Rolling 4w (7.52%)", "#94A3B8"),
        ("Ridge_WAPE_%", "Ridge Regression (6.76%)", "#F97316"),
    ]

    for idx, (col, lbl, col_hex) in enumerate(series):
        offset = (idx - 1) * w
        bars = ax.bar(x + offset, sub[col], width=w, label=lbl, color=col_hex)
        for b in bars:
            h = b.get_height()
            ax.text(b.get_x() + b.get_width() / 2, h + 0.25, f"{h:.1f}%", ha="center", va="bottom", fontsize=8, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(sub["Product_Category"], fontsize=9.5, fontweight="bold")
    ax.set_ylabel("Sai số WAPE (%)", fontsize=10, fontweight="bold")
    ax.set_ylim(0, sub[["Rolling_2w_WAPE_%", "Rolling_4w_WAPE_%", "Ridge_WAPE_%"]].values.max() * 1.22)
    ax.set_title("Backtesting: Rolling 2-Week Baseline với Rolling 4w và Ridge Regression", fontsize=11.5, fontweight="bold", pad=12)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(frameon=False, fontsize=9, ncol=3)

    plt.tight_layout()
    plt.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_replenishment_by_abc(plan: pd.DataFrame, out_path: Path) -> None:
    """Vẽ biểu đồ Số lượng cần nhập và Ngân sách vốn đề xuất cho 2 tuần tới theo nhóm ABC."""
    need = plan[plan["Suggested_Order_Qty"] > 0]
    abc_sum = need.groupby("ABC").agg(
        So_cap=("Product_ID", "count"),
        Order_Qty=("Suggested_Order_Qty", "sum"),
        Order_Cost_K=("Order_Cost_USD", lambda s: s.sum() / 1000.0),
    ).reindex(["A", "B", "C"]).fillna(0)

    plt.rcParams["font.sans-serif"] = "DejaVu Sans"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.8), facecolor="white")

    colors = ["#1D4ED8", "#3B82F6", "#93C5FD"]
    x = np.arange(len(abc_sum))

    b1 = ax1.bar(x, abc_sum["Order_Qty"], width=0.5, color=colors)
    for idx, b in enumerate(b1):
        h = b.get_height()
        cnt = int(abc_sum["So_cap"].iloc[idx])
        ax1.text(b.get_x() + b.get_width() / 2, h + abc_sum["Order_Qty"].max() * 0.02, f"{int(h):,} đv\n({cnt} cặp)", ha="center", va="bottom", fontsize=9, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels(["Nhóm A", "Nhóm B", "Nhóm C"], fontsize=10, fontweight="bold")
    ax1.set_ylabel("Số lượng đề xuất nhập (Đơn vị)", fontsize=10, fontweight="bold")
    ax1.set_ylim(0, abc_sum["Order_Qty"].max() * 1.24)
    ax1.set_title("Sản lượng Đề xuất nhập 2 Tuần tới theo ABC", fontsize=11, fontweight="bold")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)

    b2 = ax2.bar(x, abc_sum["Order_Cost_K"], width=0.5, color=colors)
    for b in b2:
        h = b.get_height()
        ax2.text(b.get_x() + b.get_width() / 2, h + abc_sum["Order_Cost_K"].max() * 0.02, f"{h:,.2f}K USD", ha="center", va="bottom", fontsize=9.5, fontweight="bold")
    ax2.set_xticks(x)
    ax2.set_xticklabels(["Nhóm A", "Nhóm B", "Nhóm C"], fontsize=10, fontweight="bold")
    ax2.set_ylabel("Ngân sách vốn nhập hàng (Nghìn USD)", fontsize=10, fontweight="bold")
    ax2.set_ylim(0, abc_sum["Order_Cost_K"].max() * 1.22)
    ax2.set_title("Ngân sách Vốn Bổ sung 2 Tuần tới theo ABC", fontsize=11, fontweight="bold")
    ax2.grid(axis="y", linestyle="--", alpha=0.4)

    fig.suptitle("Kế hoạch Bổ sung Hàng hóa Chu kỳ 2 Tuần tới", fontsize=12.5, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(out_path, dpi=300)
    plt.close(fig)


def main() -> None:
    project_root = find_project_root()
    raw_dir = project_root / "data" / "raw" / "csv"
    fig_dir = project_root / "reports" / "figures"
    out_dir = Path(__file__).resolve().parent
    abc_path = project_root / "source" / "02 abc xyz inventory doh" / "abc_xyz_products_summary.csv"
    fig_dir.mkdir(parents=True, exist_ok=True)

    sales, products, stores, inventory = load_raw_tables(raw_dir)
    bt_df, test_all = run_backtesting_benchmark(sales, products, stores)
    plan = build_replenishment_plan(sales, products, stores, inventory, abc_path)

    print("=" * 84)
    print("KẾT QUẢ MỞ RỘNG 2: BACKTESTING & HOẠCH ĐỊNH NHẬP HÀNG CHU KỲ 2 TUẦN")
    print("=" * 84)
    print("\n--- 1. KIỂM ĐỊNH NGƯỢC (WAPE % TRÊN 17 TUẦN CUỐI) ---")
    print(bt_df.round(2).to_string(index=False))

    need = plan[plan["Suggested_Order_Qty"] > 0]
    print("\n--- 2. TỔNG HỢP KẾ HOẠCH NHẬP HÀNG 2 TUẦN TỚI ---")
    print(
        f"Tổng cặp cần nhập: {len(need)} / {len(plan)} ({len(need)/len(plan)*100:.2f}%) | "
        f"Tổng lượng nhập: {int(need['Suggested_Order_Qty'].sum()):,} đv | "
        f"Tổng vốn cần chi: {need['Order_Cost_USD'].sum():,.2f} USD"
    )
    abc_tbl = need.groupby("ABC").agg(
        So_cap=("Product_ID", "count"),
        Luong_nhap=("Suggested_Order_Qty", "sum"),
        Von_nhap_USD=("Order_Cost_USD", "sum"),
    )
    abc_tbl["Ty_trong_Von_%"] = abc_tbl["Von_nhap_USD"] / abc_tbl["Von_nhap_USD"].sum() * 100
    print(abc_tbl.round(2))

    print("\n--- 3. TOP 5 CẶP CỬA HÀNG - SẢN PHẨM CẦN NHẬP NHIỀU NHẤT ---")
    print(
        need.sort_values("Suggested_Order_Qty", ascending=False)[
            ["Store_Name", "Product_Name", "ABC_XYZ", "Stock_On_Hand", "Forecast_2w_Units", "Suggested_Order_Qty", "Order_Cost_USD"]
        ]
        .head(5)
        .round(2)
        .to_string(index=False)
    )

    plot_backtest_comparison(bt_df, fig_dir / "backtest_wape_comparison.png")
    plot_rolling_2w_forecasts(test_all, bt_df, fig_dir / "rolling_2w_actual_vs_predicted.png")
    plot_replenishment_by_abc(plan, fig_dir / "replenishment_plan_by_abc.png")

    bt_df.to_csv(out_dir / "backtest_model_comparison.csv", index=False, encoding="utf-8-sig")
    plan.to_csv(out_dir / "replenishment_plan_2weeks.csv", index=False, encoding="utf-8-sig")
    print(f"\nĐã xuất biểu đồ tại: {fig_dir}")
    print(f"Đã xuất bảng CSV tại: {out_dir}")


if __name__ == "__main__":
    main()
