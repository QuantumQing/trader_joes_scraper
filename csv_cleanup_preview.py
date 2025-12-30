import pandas as pd

def preview_csv(file_path):
    # Read the CSV file with pandas
    df = pd.read_csv(file_path)
    
    # Drop the first row
    df = df.iloc[1:]
    
    # Filter out rows where availability == 0 or blank (including string '0')
    if 'availability' in df.columns:
        df = df[df['availability'].notna() & (df['availability'] != 0) & (df['availability'] != '0')]
    
    # Remove columns 'store code' and 'sku' if they exist
    for col in ['store code', 'sku']:
        if col in df.columns:
            df = df.drop(columns=[col])
    
    # Remove duplicates by 'item_title', keeping the row with the most recent 'inserted_at'
    if 'item_title' in df.columns and 'inserted_at' in df.columns:
        df['inserted_at'] = pd.to_datetime(df['inserted_at'], errors='coerce')
        df = df.sort_values('inserted_at', ascending=False)
        df = df.drop_duplicates(subset='item_title', keep='first')
        # Remove the 'inserted_at' column after deduplication
        df = df.drop(columns=['inserted_at'])
    
    # Get headers
    headers = df.columns.tolist()
    
    # Print headers
    print("Headers:")
    print(headers)
    
    # Print first 5 observations
    print("\nFirst 5 observations:")
    print(df.head())
    
    # Remove 'store code' and 'availability' columns before saving if they exist
    for col in ['store code', 'availability']:
        if col in df.columns:
            df = df.drop(columns=[col])
    
    # Save cleaned dataframe to new CSV file
    cleaned_file_path = r"C:\Users\nadee\Downloads\traderjoes-clean.csv"
    df.to_csv(cleaned_file_path, index=False)
    print(f"\nCleaned CSV saved to: {cleaned_file_path}")

if __name__ == "__main__":
    file_path = r"C:\Users\nadee\Downloads\traderjoes-dump.csv"
    preview_csv(file_path)
