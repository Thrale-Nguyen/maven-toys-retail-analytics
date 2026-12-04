"""
Mở rộng 1 (CLO3): Phân tích Ma trận ABC-XYZ kết hợp Đánh giá Vòng quay Tồn kho (DOH)
Đề tài: Phân tích hiệu quả kinh doanh và tối ưu tồn kho chuỗi bán lẻ Maven Toys.

Phương pháp:
1. Phân loại ABC (Pareto): Xếp hạng 35 sản phẩm theo tỷ trọng đóng góp Doanh thu (<=80%: A, 80-95%: B, >95%: C).
2. Phân loại XYZ (Độ ổn định cầu): Tính Hệ số biến thiên tuần (CV = std / mean) và phân nhóm X, Y, Z theo phân vị 33% & 67%.
3. Đánh giá Vòng quay Tồn kho (DOH - Days On Hand): Chia lượng tồn kho tức thời (Stock_On_Hand) cho tốc độ bán
   bình quân ngày trên 638 ngày lịch thực tế (01/01/2022 - 30/09/2023), hoàn toàn không giả định Lead Time L.
"""

from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


def find_project_root() -> Path:
    """Tìm thư mục gốc dự án chứa thư mục data/raw/csv."""
    current = Path(__file__).resolve()
    for parent in [current.parent, *current.parents]:
        if (parent / "data" / "raw" / "csv").exists():
            return parent
    raise FileNotFoundError("Không tìm thấy thư mục data/raw/csv trong cây thư mục dự án.")


def load_and_clean_data(raw_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Nạp 4 bảng CSV gốc và chuẩn hóa kiểu dữ liệu tiền tệ, ngày tháng."""
    sales = pd.read_csv(raw_dir / "sales.csv")
    products = pd.read_csv(raw_dir / "products.csv")
    stores = pd.read_csv(raw_dir / "stores.csv")
    inventory = pd.read_csv(raw_dir / "inventory.csv")

    for col in ("Product_Cost", "Product_Price"):
        products[col] = (
            products[col]
            .astype(str)
            .str.replace("$", "", regex=False)
            .str.strip()
            .astype(float)
        )

    sales["Date"] = pd.to_datetime(sales["Date"])
    sales = sales.merge(
        products[["Product_ID", "Product_Name", "Product_Category", "Product_Cost", "Product_Price"]],
        on="Product_ID",
        how="left",
    )
    sales["Revenue"] = sales["Units"] * sales["Product_Price"]
    sales["Gross_Profit"] = sales["Units"] * (sales["Product_Price"] - sales["Product_Cost"])
    return sales, products, stores, inventory


def classify_abc_xyz(sales: pd.DataFrame) -> tuple[pd.DataFrame, float, float]:
    """Phân loại 35 sản phẩm theo Ma trận ABC (Doanh thu Pareto) và XYZ (CV theo tuần)."""
    # Phân loại ABC
    abc_df = (
        sales.groupby(["Product_ID", "Product_Name", "Product_Category"], as_index=False)[
            ["Revenue", "Gross_Profit", "Units"]
        ]
        .sum()
        .sort_values("Revenue", ascending=False)
        .reset_index(drop=True)
    )
    abc_df["Revenue_Share_%"] = abc_df["Revenue"] / abc_df["Revenue"].sum() * 100
    abc_df["Cum_Revenue_%"] = abc_df["Revenue"].cumsum() / abc_df["Revenue"].sum() * 100
    abc_df["ABC"] = np.where(
        abc_df["Cum_Revenue_%"] <= 80.0,
        "A",
        np.where(abc_df["Cum_Revenue_%"] <= 95.0, "B", "C"),
    )

    # Phân loại XYZ dựa trên chuỗi sản lượng bán theo tuần (CV = std / mean)
    sales_weekly = (
        sales.assign(Week=sales["Date"].dt.to_period("W"))
        .groupby(["Product_ID", "Week"], as_index=False)["Units"]
        .sum()
    )
    cv_df = sales_weekly.groupby("Product_ID")["Units"].agg(["mean", "std"]).reset_index()
    cv_df["CV_Weekly"] = cv_df["std"] / cv_df["mean"]

    q33, q66 = cv_df["CV_Weekly"].quantile([0.33, 0.67]).values
    cv_df["XYZ"] = np.where(
        cv_df["CV_Weekly"] <= q33,
        "X",
        np.where(cv_df["CV_Weekly"] <= q66, "Y", "Z"),
    )

    classified = abc_df.merge(cv_df[["Product_ID", "mean", "std", "CV_Weekly", "XYZ"]], on="Product_ID")
    classified = classified.rename(columns={"mean": "Weekly_Mean_Units", "std": "Weekly_Std_Units"})
    classified["ABC_XYZ"] = classified["ABC"] + classified["XYZ"]
    return classified, float(q33), float(q66)


def evaluate_inventory_doh(
    sales: pd.DataFrame,
    products: pd.DataFrame,
    stores: pd.DataFrame,
    inventory: pd.DataFrame,
    product_cls: pd.DataFrame,
) -> pd.DataFrame:
    """Tính tốc độ bán bình quân ngày trên 638 ngày lịch và Số ngày tồn kho đủ bán (DOH)."""
    total_calendar_days = (sales["Date"].max() - sales["Date"].min()).days + 1

    store_prod_sales = (
        sales.groupby(["Store_ID", "Product_ID"], as_index=False)["Units"]
        .sum()
        .rename(columns={"Units": "Total_Units_Sold"})
    )
    store_prod_sales["Avg_Daily_Units"] = store_prod_sales["Total_Units_Sold"] / total_calendar_days

    inv_eval = (
        inventory.merge(
            products[["Product_ID", "Product_Name", "Product_Category", "Product_Cost", "Product_Price"]],
            on="Product_ID",
            how="left",
        )
        .merge(stores[["Store_ID", "Store_Name", "Store_City", "Store_Location"]], on="Store_ID", how="left")
        .merge(product_cls[["Product_ID", "ABC", "XYZ", "ABC_XYZ", "CV_Weekly"]], on="Product_ID", how="left")
        .merge(store_prod_sales, on=["Store_ID", "Product_ID"], how="left")
    )

    inv_eval["Total_Units_Sold"] = inv_eval["Total_Units_Sold"].fillna(0).astype(int)
    inv_eval["Avg_Daily_Units"] = inv_eval["Avg_Daily_Units"].fillna(0.0)
    inv_eval["Inventory_Cost_Value"] = inv_eval["Stock_On_Hand"] * inv_eval["Product_Cost"]

    inv_eval["DOH"] = np.where(
        inv_eval["Stock_On_Hand"] == 0,
        0.0,
        np.where(inv_eval["Avg_Daily_Units"] > 0, inv_eval["Stock_On_Hand"] / inv_eval["Avg_Daily_Units"], np.inf),
    )

    def assign_doh_status(doh: float) -> str:
        if doh == 0:
            return "Cạn hàng (0 ngày)"
        if doh <= 7:
            return "Sắp thiếu (<= 7 ngày)"
        if doh <= 60:
            return "Ổn định (7 - 60 ngày)"
        return "Đọng vốn (> 60 ngày)"

    inv_eval["DOH_Status"] = inv_eval["DOH"].apply(assign_doh_status)
    return inv_eval


def plot_abc_xyz_heatmap(product_cls: pd.DataFrame, inv_eval: pd.DataFrame, out_path: Path) -> None:
    """Vẽ và lưu biểu đồ Heatmap Ma trận ABC-XYZ (3x3) chuẩn 300 DPI."""
    abc_order = ["A", "B", "C"]
    xyz_order = ["X", "Y", "Z"]

    counts = np.zeros((3, 3), dtype=int)
    rev_pct = np.zeros((3, 3))
    inv_pct = np.zeros((3, 3))

    tot_rev = product_cls["Revenue"].sum()
    tot_inv = inv_eval["Inventory_Cost_Value"].sum()

    for i, a in enumerate(abc_order):
        for j, x in enumerate(xyz_order):
            sub_p = product_cls[(product_cls["ABC"] == a) & (product_cls["XYZ"] == x)]
            sub_i = inv_eval[(inv_eval["ABC"] == a) & (inv_eval["XYZ"] == x)]
            counts[i, j] = len(sub_p)
            rev_pct[i, j] = sub_p["Revenue"].sum() / tot_rev * 100
            inv_pct[i, j] = sub_i["Inventory_Cost_Value"].sum() / tot_inv * 100

    plt.rcParams["font.sans-serif"] = "DejaVu Sans"
    fig, ax = plt.subplots(figsize=(8.5, 6.5), facecolor="white")
    ax.imshow(rev_pct, cmap="Blues", vmin=0, vmax=max(rev_pct.max(), 1))

    ax.set_xticks(range(3))
    ax.set_xticklabels(["X (Ổn định)", "Y (Biến động vừa)", "Z (Thất thường)"], fontsize=10.5, fontweight="bold")
    ax.set_yticks(range(3))
    ax.set_yticklabels(["A (<= 80% DT)", "B (80 - 95% DT)", "C (> 95% DT)"], fontsize=10.5, fontweight="bold")
    ax.set_title(
        "Ma trận Phân loại Sản phẩm ABC-XYZ (Số SP | % Doanh thu | % Vốn tồn kho)",
        fontsize=12,
        fontweight="bold",
        pad=14,
        color="#0F172A",
    )

    for i in range(3):
        for j in range(3):
            txt_color = "white" if rev_pct[i, j] > rev_pct.max() * 0.55 else "#0F172A"
            label = f"{abc_order[i]}{xyz_order[j]} ({counts[i, j]} SP)\nDT: {rev_pct[i, j]:.2f}%\nVốn: {inv_pct[i, j]:.2f}%"
            ax.text(j, i, label, ha="center", va="center", color=txt_color, fontsize=10, fontweight="bold")

    plt.tight_layout()
    plt.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_doh_distribution(inv_eval: pd.DataFrame, out_path: Path) -> None:
    """Vẽ và lưu biểu đồ phân bổ vốn lưu kho theo ngưỡng DOH và nhóm ABC chuẩn 300 DPI."""
    doh_order = ["Cạn hàng (0 ngày)", "Sắp thiếu (<= 7 ngày)", "Ổn định (7 - 60 ngày)", "Đọng vốn (> 60 ngày)"]
    piv_val = (
        inv_eval.pivot_table(index="DOH_Status", columns="ABC", values="Inventory_Cost_Value", aggfunc="sum", fill_value=0)
        .reindex(doh_order)
        / 1000.0
    )
    piv_cnt = inv_eval.groupby("DOH_Status")["Stock_On_Hand"].count().reindex(doh_order)

    plt.rcParams["font.sans-serif"] = "DejaVu Sans"
    fig, ax = plt.subplots(figsize=(9.5, 5.8), facecolor="white")

    colors = {"A": "#1D4ED8", "B": "#3B82F6", "C": "#93C5FD"}
    x_pos = np.arange(len(doh_order))
    bottom = np.zeros(len(doh_order))

    for col in ["A", "B", "C"]:
        vals = piv_val[col].values
        ax.bar(x_pos, vals, bottom=bottom, width=0.52, label=f"Nhóm {col}", color=colors[col])
        bottom += vals

    for idx, total_k in enumerate(bottom):
        cnt = int(piv_cnt.iloc[idx])
        ax.text(
            idx,
            total_k + 4.0,
            f"{total_k:,.2f}K USD\n({cnt} cặp)",
            ha="center",
            va="bottom",
            fontsize=9.5,
            fontweight="bold",
            color="#0F172A",
        )

    ax.set_xticks(x_pos)
    ax.set_xticklabels(doh_order, fontsize=10, fontweight="bold")
    ax.set_ylabel("Giá trị Vốn lưu kho (Nghìn USD)", fontsize=10.5, fontweight="bold")
    ax.set_ylim(0, bottom.max() * 1.22)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.set_title(
        "Phân bổ Vốn lưu kho theo Số ngày Tồn kho Đủ bán (DOH) và Nhóm ABC",
        fontsize=12,
        fontweight="bold",
        pad=14,
        color="#0F172A",
    )
    ax.legend(title="Nhóm Pareto", frameon=False, fontsize=9.5)

    plt.tight_layout()
    plt.savefig(out_path, dpi=300)
    plt.close(fig)


def print_summary_report(product_cls: pd.DataFrame, inv_eval: pd.DataFrame, q33: float, q66: float) -> None:
    """In bảng số liệu đối chứng chi tiết ra console."""
    print("=" * 72)
    print("KẾT QUẢ MỞ RỘNG 1: MA TRẬN ABC-XYZ & ĐÁNH GIÁ VÒNG QUAY TỒN KHO (DOH)")
    print("=" * 72)
    print(f"Ngưỡng phân vị CV tuần: X <= {q33:.4f} | Y: ({q33:.4f}, {q66:.4f}] | Z > {q66:.4f}")

    print("\n--- 1. THỐNG KÊ THEO NHÓM ABC ---")
    abc_sum = product_cls.groupby("ABC").agg(
        So_SP=("Product_ID", "count"),
        Doanh_thu_USD=("Revenue", "sum"),
        Loi_nhuan_USD=("Gross_Profit", "sum"),
    )
    abc_sum["Ty_trong_DT_%"] = abc_sum["Doanh_thu_USD"] / abc_sum["Doanh_thu_USD"].sum() * 100
    print(abc_sum.round(2))

    print("\n--- 2. THỐNG KÊ MA TRẬN 9 Ô ABC-XYZ ---")
    mat_sum = (
        inv_eval.groupby("ABC_XYZ")
        .agg(
            So_cap=("Product_ID", "count"),
            Tong_ton=("Stock_On_Hand", "sum"),
            Von_ton_USD=("Inventory_Cost_Value", "sum"),
        )
        .join(product_cls.groupby("ABC_XYZ").agg(So_SP=("Product_ID", "count"), Doanh_thu_USD=("Revenue", "sum")))
    )
    mat_sum["Ty_trong_DT_%"] = mat_sum["Doanh_thu_USD"] / product_cls["Revenue"].sum() * 100
    mat_sum["Ty_trong_Von_%"] = mat_sum["Von_ton_USD"] / inv_eval["Inventory_Cost_Value"].sum() * 100
    print(mat_sum[["So_SP", "Doanh_thu_USD", "Ty_trong_DT_%", "Tong_ton", "Von_ton_USD", "Ty_trong_Von_%"]].round(2))

    print("\n--- 3. PHÂN BỔ THEO NGƯỠNG SỐ NGÀY ĐỦ BÁN (DOH) ---")
    doh_sum = inv_eval.groupby("DOH_Status").agg(
        So_cap=("Product_ID", "count"),
        Tong_ton=("Stock_On_Hand", "sum"),
        Von_ton_USD=("Inventory_Cost_Value", "sum"),
    )
    doh_sum["Ty_trong_Cap_%"] = doh_sum["So_cap"] / len(inv_eval) * 100
    doh_sum["Ty_trong_Von_%"] = doh_sum["Von_ton_USD"] / inv_eval["Inventory_Cost_Value"].sum() * 100
    print(doh_sum.round(2))

    print("\n--- 4. CHI TIẾT NHÓM A ĐANG SẮP THIẾU (0 < DOH <= 7 NGÀY) ---")
    a_short = inv_eval[(inv_eval["ABC"] == "A") & (inv_eval["DOH_Status"] == "Sắp thiếu (<= 7 ngày)")]
    print(f"Số cặp nhóm A sắp thiếu: {len(a_short)} / {len(inv_eval[inv_eval['DOH_Status'] == 'Sắp thiếu (<= 7 ngày)'])} cặp sắp thiếu")
    print(
        a_short.sort_values("Avg_Daily_Units", ascending=False)[
            ["Store_Name", "Product_Name", "ABC_XYZ", "Stock_On_Hand", "Avg_Daily_Units", "DOH"]
        ]
        .head(5)
        .round(2)
        .to_string(index=False)
    )

    print("\n--- 5. CHI TIẾT NHÓM ĐỌNG VỐN (DOH > 60 NGÀY) THEO ABC ---")
    slow = inv_eval[inv_eval["DOH_Status"] == "Đọng vốn (> 60 ngày)"].groupby("ABC").agg(
        So_cap=("Product_ID", "count"),
        Von_ton_USD=("Inventory_Cost_Value", "sum"),
    )
    print(slow.round(2))


def main() -> None:
    project_root = find_project_root()
    raw_dir = project_root / "data" / "raw" / "csv"
    fig_dir = project_root / "reports" / "figures"
    out_dir = Path(__file__).resolve().parent
    fig_dir.mkdir(parents=True, exist_ok=True)

    sales, products, stores, inventory = load_and_clean_data(raw_dir)
    product_cls, q33, q66 = classify_abc_xyz(sales)
    inv_eval = evaluate_inventory_doh(sales, products, stores, inventory, product_cls)

    print_summary_report(product_cls, inv_eval, q33, q66)

    plot_abc_xyz_heatmap(product_cls, inv_eval, fig_dir / "abc_xyz_matrix_heatmap.png")
    plot_doh_distribution(inv_eval, fig_dir / "doh_inventory_value_distribution.png")

    product_cls.to_csv(out_dir / "abc_xyz_products_summary.csv", index=False, encoding="utf-8-sig")
    inv_eval.to_csv(out_dir / "inventory_doh_action_list.csv", index=False, encoding="utf-8-sig")
    print(f"\nĐã xuất biểu đồ tại: {fig_dir}")
    print(f"Đã xuất bảng CSV tại: {out_dir}")


if __name__ == "__main__":
    main()
