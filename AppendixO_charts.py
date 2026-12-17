# ------------------------------------------------------------------
### PURPOSE: ###

# Create annual mean charts and ad hoc data visualizations for annual Appendix O Air Toxics reports
# Requires 'merged_data_processed.csv' file created by 'data_preprocessing.py' script
#

# Input: 
#       'merged_data_processed.csv'

# Output:
#       Folder of annual mean bar charts and visualizations for annual Appendix O Air Toxics reports

# ------------------------------------------------------------------

#%%  
### Load in necessary packages ###

# from toxicsdata_functions import unit_convert
import math
import numpy as np
import xarray as xr
import os 
import zipfile
import pandas as pd
import openpyxl
import glob as glob
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import plotly.express as px
from scipy import stats 
import seaborn as sns

#%%
'''
Convert data in ng/m3 to ug/m3. Saves list of units in data
'''
def unit_convert(dataframe):

    # Read in data
    data = dataframe # Add .copy() if we want to leave original dataframe unchanged

    # Define list of units
    units_list = data['Units'].unique()

    cond = data['Units'].str.contains('nano', case=False) # Where 'Units' = 'Nanograms/m3' is True
    num_ngVals = np.count_nonzero(data['Units'].str.contains('nano', case=False))

    if num_ngVals > 0:
        
        # Convert Sample Values from ng/m3 to ug/m3
        data.loc[cond, 'Sample Value'] = data[cond]['Sample Value'].div(1000.0)
        data.loc[cond, 'Units'] = units_list[2]


    return data

#%%

# Set directory to save figures
fig_dir = os.path.abspath(r"C:\Users\378306\OneDrive - State of Oklahoma\\Toxics\\Appendix O Annual Reports\\Figures\\")
os.makedirs(fig_dir, exist_ok=True) # creates 'Figures' sub-directory if doesn't exist


# Load all years of data
all_data = pd.read_csv('merged_data_processed.csv')
all_data['Date'] = pd.to_datetime(all_data['Date'])


# Filter for 10-yr period 2016-2025 (inclusive)
df = all_data[all_data["Date"].dt.year.between(2016, 2025)]


# Code to check that the 'MAAC ppb' column contains only numeric values (float or int) and no strings. I.e. only one data type
# print(df[['MAAC ppb', 'MAAC ug/m3']].apply(type).value_counts())

#%%

# Convert values in 'Sample Value' column from ng/m3 to ug/m3 if necessary
df = unit_convert(df)
#TODO: Add code to update the Unit Code column to reflect the new units (ug/m3) where conversions were made


#%%
### 1. Calculate quarterly statistics ###

# For each year/pollutant/site, 
# calculate quarterly mean and max values 

# Create a new column for quarter   
df['Quarter'] = pd.to_datetime(df['Date']).dt.to_period('Q')

# Create a new column for quarter number (1-4)
df['Quarter_Number'] = pd.to_datetime(df['Date']).dt.quarter

# Create a new column for year
df['Year'] = pd.to_datetime(df['Date']).dt.year

# Group by year, quarter, pollutant, and site, then calculate mean, max, and count
quarterly_stats = df.groupby(['Year', 'Quarter_Number', 'Parameter', 'Site ID']).agg(
    Sample_Average=('Sample Value', 'mean'),
    Sample_Max=('Sample Value', 'max'),
    Sample_Count=('Sample Value', 'count'),
    Sample_Std=('Sample Value', 'std'), # sample standard deviation
    Sample_sem=('Sample Value', 'sem') # standard error of the mean
).reset_index() 

# Calculate the student t-value for 95% confidence interval based on sample size
t_value = stats.t.ppf(0.975, df=quarterly_stats['Sample_Count'] - 1)  # two-tailed # 0.975 corresponds to (1 - alpha/2)

# Calculate the margin of error for the confidence interval
margin_of_error = t_value * (quarterly_stats['Sample_Std'] / np.sqrt(quarterly_stats['Sample_Count']))

# Calculate confidence intervals for each site and quarter
quarterly_stats['Sample_CI_Lower'] = quarterly_stats['Sample_Average'] - margin_of_error
quarterly_stats['Sample_CI_Upper'] = quarterly_stats['Sample_Average'] + margin_of_error

### 2. Calculate annual statistics ###

# Calculate the annual mean, max, count, and stdev for each pollutant and site
annual_stats = df.groupby(['Year', 'Parameter', 'Site ID']).agg(
    Annual_Avg=('Sample Value', 'mean'),
    Annual_Max=('Sample Value', 'max'),
    Annual_Count=('Sample Value', 'count'),
    Annual_Std=('Sample Value', 'std'), # sample standard deviation
    Annual_sem=('Sample Value', 'sem') # standard error of the mean
).reset_index()
    

# Calculate the student t-value for 95% confidence interval based on sample size 
t_value = stats.t.ppf(0.975, df=annual_stats['Annual_Count'] - 1)  # two-tailed # 0.975 corresponds to (1 - alpha/2)

# Calculate the margin of error for the confidence interval
ann_margin_of_error = t_value * (annual_stats['Annual_Std'] / np.sqrt(annual_stats['Annual_Count']))

# Calculate confidence intervals for each site and quarter
annual_stats['Annual_CI_Lower'] = annual_stats['Annual_Avg'] - ann_margin_of_error
annual_stats['Annual_CI_Upper'] = annual_stats['Annual_Avg'] + ann_margin_of_error

#%%

# Define list of pollutants to plot
pollutants = df['Parameter'].unique()

# Grab the annual mean data for a specific pollutant (e.g., Formaldehyde) to create a bar chart
table = annual_stats.loc[annual_stats['Parameter'] == 'Vinyl chloride']

# Reset the index 
table.reset_index(inplace=True) 


table.pivot(index='Year', columns='Site ID', values='Annual_Avg')
print(table)

#%%

# Define a helper function to get the MAAC value for a given pollutant and unit
def get_maac_value(pollutant_data, unit):
    unit_lower = str(unit).strip().lower()

    if "ppb" in unit_lower or "parts per billion" in unit_lower:
        maac_column = "MAAC ppb"
    elif "ug/m" in unit_lower or "microgram" in unit_lower:
        maac_column = "MAAC ug/m3"
    else:
        raise ValueError(f"Unsupported unit for MAAC lookup: {unit}")

    values = pollutant_data[maac_column].dropna()
    return values.iloc[0] if not values.empty else None


#%%

for i in pollutants:
    print(f"Parameter={i}. dtype={type(i)}")

    # Retrieve the units for the pollutant being plotted (e.g., ppb, ug/m3)
    unit = (df.loc[df["Parameter"] == i, "Units"].iloc[0])
    print(unit)

    # Retrieve the MAAC value in correct units (i.e. ppb or ug/m3) for the pollutant being plotted
    pollutant_data = df.loc[df["Parameter"] == i]
    maac_value = get_maac_value(pollutant_data, unit) # Use helper function to get MAAC threshold value for pollutant in correct units (ppb or ug/m3)
    print(f"MAAC={maac_value}")

    # Grab rows of mean data from annual_stats for specified pollutant (e.g., Formaldehyde) to create annual mean grouped bar chart
    pollutant_stats = annual_stats.loc[annual_stats['Parameter'] == i]
    # print(pollutant_stats.head(5))

    # Reset index to # from 0 increasing; retains Site Num as column ()
    pollutant_stats.reset_index(inplace=True) # Reset index from Site Num to #; retains Site Num as column ()

    # Pivot table to create a new DataFrame with years as rows, site numbers as columns, and annual mean values as the data
    pivot = pollutant_stats.pivot(index='Year', columns='Site ID', values='Annual_Avg')
    print(pivot.head(5))

    # List of years ['2015', '2016', ... '2026']
    row_labels = pivot.index # List of years ['2015', '2016', ... '2024']
    # print(row_labels)


    # Define bar parameters for plotting annual mean bar charts for each pollutant and site
    barWidth = 0.1 # the width of the bars
    # TODO Make sure to know where param_code is defined
    # TODO: Generalize bar_x definition
    bar_x = np.arange(len(pivot[pivot.columns[0]]))  # Counts number of rows in pivot table, then returns an array of indices 0 to len(pivot[pivot.columns[0]])-1 (e.g. [0 1 2 3 4 5 6 7 8 9] for 10 yrs of data)
    width = 0.1  
    multiplier = 0
    inc = 0

    colors_dict = { #Assign specific color for each site num
        65 : '#FCC200', 97 : '#663695', 101 : '#ECA6D9', 179 : '#6AA744', 
        235 : '#4DCCBE', 417 : '#4622C6',522 : '#E17A51', 1037 : '#D322B0', 1127 : '#D3EE91'}

    fig, ax = plt.subplots(figsize = (20,8), layout="constrained") # , layout='constrained'

    for n in range(len(pivot.columns)):
           # print("Plotting Site Num = " + str(pivot.columns[n]))
            offset = barWidth * multiplier # offset to increment bar_x positions for each rect group
            site_label = pivot.columns[n] # Returns label of site whose data being plotted ; #pivot.columns = [65, 97, 101, 179, 235, 417, 522, 1037, 1127] # Site IDs for pollutant being plotted
            site_n_data = pivot[pivot.columns[n]] # Data to plot at each site for multiple yrs
            #print((bar_x+offset))
            rects = ax.bar(bar_x + offset, site_n_data, width=barWidth, label=site_label,
                        color=colors_dict.get(site_label)) 
            #ax.bar_label(rects, padding=3) # Adds value labels to each bar
            multiplier +=1 #Increments to shift offset for plotting next group of bars (prevents bars overlapping)

    xticks2 = (bar_x+barWidth) +0.2
    minor_xticks = (bar_x+barWidth) + 0.8

    # Add some text for labels, title and custom x-axis tick labels, etc.
    ylabel = (df.loc[df['Parameter'] == i, 'Units'].unique())[0] # Locate units of pollutant being plotted (e.g., ppb, ug/m3)
    ax.set_ylabel(f'{ylabel}', fontsize = 20) # (annual means by site) # Set y-axis label to pollutant unit
    ax.set_title(f'{i} (annual means by site)', fontsize = 36) # Set title to pollutant name 
    # ax.set_xticks((bar_x + barWidth)) #labels=yrs_list, ,  fontsize=14;  bar_x + barWidth gives relative xtick locations
    # ax.set_xticklabels(
    # ax.set_xlim()
    ax.set_xlim((-0.4,10.))
    # TODO: Double check if I should remove next line ax.legend
    # ax.legend(loc='upper left', ncols=9, bbox_to_anchor=(0, -0.05), fancybox=True, fontsize=16)
    ax.tick_params(axis='both')

    default_xticks = ax.get_xticks()
    xtick_labels = pivot.index # the xtick labels (yrs_list) # Row labels of pivot table
    #print(f"xtick_labels={xtick_labels}")

    if maac_value is not None:
        ax.axhline(y=maac_value, color='red', linestyle='--', linewidth=2) # , label=f'MAAC {maac_value} {unit}'# Add horizontal line for MAAC threshold value for pollutant being plotted


    ax.xaxis.set_major_locator(ticker.FixedLocator(xticks2))
    ax.xaxis.set_major_formatter(ticker.FixedFormatter(xtick_labels))
    ax.tick_params(which='major', width=0, length=0, labelsize=22, pad=8)

    # Format minor xticks - ticks between each set of bars
    ax.xaxis.set_minor_locator(ticker.FixedLocator(minor_xticks))
    ax.tick_params(which='minor', width=3, length=10, direction='inout')

    ax.set_axisbelow(True)
    ax.yaxis.grid(True, which='major', alpha=0.6, color='grey', linewidth=0.5)

    # Adjust layout to prevent legend from overlapping with x-axis label
    ax.autoscale_view()

    # Show plot in interactive window
    plt.show()

    # Explicitly close the figure to free memory
    plt.close(fig)


#%%

#%%


### VERSION 2 OF BAR CHARTS USING BROKEN Y-AXIS TO SHOW MAAC THRESHOLD LINE ###


colors_dict = { #Assign specific color for each site num
    65 : '#FCC200', 97 : '#663695', 101 : '#ECA6D9', 179 : '#6AA744', 
    235 : '#4DCCBE', 417 : '#4622C6',522 : '#E17A51', 1037 : '#D322B0', 1127 : '#D3EE91'}

for i in pollutants:
    print(f"Parameter={i}. dtype={type(i)}")

    # Retrieve the MAAC value in correct units (i.e. ppb or ug/m3) for the pollutant being plotted
    pollutant_data = df.loc[df["Parameter"] == i]

   # Retrieve the units for the pollutant being plotted (e.g., ppb, ug/m3)
    unit = pollutant_data["Units"].iloc[0]
    print(unit)

    # Use helper function to get MAAC threshold value for pollutant in correct units (ppb or ug/m3)
    maac_value = get_maac_value(pollutant_data, unit) 
    print(f"MAAC={maac_value}")


    # Grab rows of mean data from annual_stats for specified pollutant (e.g., Formaldehyde) to create annual mean grouped bar chart
    pollutant_stats = annual_stats.loc[annual_stats['Parameter'] == i]
    # print(pollutant_stats.head(5))

    # Reset index to # from 0 increasing; retains Site Num as column ()
    pollutant_stats.reset_index(inplace=True) # Reset index from Site Num to #; retains Site Num as column ()

    # Pivot table to create a new DataFrame with years as rows, site numbers as columns, and annual mean values as the data
    pivot = pollutant_stats.pivot(index='Year', columns='Site ID', values='Annual_Avg')
    print(pivot.head(5))

    # List of years ['2015', '2016', ... '2026']
    # row_labels = pivot.index # List of years ['2015', '2016', ... '2024']
    # print(row_labels)


    # Define bar parameters for plotting annual mean bar charts for each pollutant and site
    barWidth = 0.1 # the width of the bars
    # TODO Make sure to know where param_code is defined
    # TODO: Generalize bar_x definition
    bar_x = np.arange(len(pivot[pivot.columns[0]]))  # Counts number of rows in pivot table, then returns an array of indices 0 to len(pivot[pivot.columns[0]])-1 (e.g. [0 1 2 3 4 5 6 7 8 9] for 10 yrs of data)
   # TODO: Check if width, multiplier, and inc are needed for below
   #  width = 0.1  
   # multiplier = 0
   #  inc = 0

    #colors_dict = { #Assign specific color for each site num
    #    65 : '#FCC200', 97 : '#663695', 101 : '#ECA6D9', 179 : '#6AA744', 
    #    235 : '#4DCCBE', 417 : '#4622C6',522 : '#E17A51', 1037 : '#D322B0', 1127 : '#D3EE91'}



   # fig, ax = plt.subplots(figsize = (20,8), layout="constrained") # , layout='constrained'

    #for n in range(len(pivot.columns)):
    #       # print("Plotting Site Num = " + str(pivot.columns[n]))
    #        offset = barWidth * multiplier # offset to increment bar_x positions for each rect group
    #        site_label = pivot.columns[n] # Returns label of site whose data being plotted ; #pivot.columns = [65, 97, 101, 179, 235, 417, 522, 1037, 1127] # Site IDs for pollutant being plotted
    #        site_n_data = pivot[pivot.columns[n]] # Data to plot at each site for multiple yrs
    #        #print((bar_x+offset))
    #        rects = ax.bar(bar_x + offset, site_n_data, width=barWidth, label=site_label,
    #                    color=colors_dict.get(site_label)) 
    #        #ax.bar_label(rects, padding=3) # Adds value labels to each bar
    #        multiplier +=1 #Increments to shift offset for plotting next group of bars (prevents bars overlapping)

    # Locate maximum value in the pivot table to determine if broken y-axis is needed for plotting MAAC threshold line
    data_max = float(pivot.max().max()) 
    use_broken_axis = ( # Conditions to be true for using broken y-axis to show MAAC threshold line
        maac_value is not None
        and data_max > 0
        and maac_value > data_max * 1.25
    )

    # If use_broken_axis is True, create a figure with two subplots (top and bottom) to show the MAAC threshold line clearly.
    # Otherwise, create a single subplot.
    if use_broken_axis:
        fig, (ax_top, ax_bot) = plt.subplots(
            2, 1, sharex=True, figsize=(20, 9),
            gridspec_kw={"height_ratios": [1, 3]},
            layout="constrained",
        )
        plot_axes = (ax_top, ax_bot)
    else:
        fig, ax_bot = plt.subplots(figsize=(20, 9), layout="constrained")
        ax_top = None
        plot_axes = (ax_bot,)

    for axis in plot_axes:
        multiplier = 0
        for site_id in pivot.columns:
            axis.bar(
                bar_x + barWidth * multiplier,
                pivot[site_id],
                width=barWidth,
                label=site_id,
                color=colors_dict.get(site_id),
            )
            multiplier += 1



    xticks2 = (bar_x+barWidth) +0.2
    minor_xticks = (bar_x+barWidth) + 0.8


    ax = ax_bot
    title_axis = ax_top if use_broken_axis else ax_bot


    # Add some text for labels, title and custom x-axis tick labels, etc.
    ylabel = (df.loc[df['Parameter'] == i, 'Units'].unique())[0] # Locate units of pollutant being plotted (e.g., ppb, ug/m3)
    ax.set_ylabel(f'{ylabel}', fontsize = 20) # (annual means by site) # Set y-axis label to pollutant unit
    
    
    title_axis.set_title(f'{i} (Annual means by site)', fontsize=36) # rf"$\mathbf{{{i}}}$ to bold the title
    # ax.set_title(f'{i} (annual means by site)', fontsize = 36) # Set title to pollutant name 
    # ax.set_xticks((bar_x + barWidth)) #labels=yrs_list, ,  fontsize=14;  bar_x + barWidth gives relative xtick locations
    # ax.set_xticklabels(
    # ax.set_xlim()
    ax.set_xlim((-0.4,10.))
    # TODO: Double check if I should remove next line ax.legend
    # ax.legend(loc='upper left', ncols=9, bbox_to_anchor=(0, -0.1), fancybox=True, fontsize=16)
    # ax.tick_params(axis='both')

    default_xticks = ax.get_xticks()
    xtick_labels = pivot.index # the xtick labels (yrs_list) # Row labels of pivot table
    #print(f"xtick_labels={xtick_labels}")

    # If pollutant as a MAAC threshold value, add a horizontal line to the plot to indicate the MAAC threshold.
    # If the MAAC threshold is significantly higher than the data, use a broken y-axis to show the MAAC line 
    if use_broken_axis:
        # Set the y-limits for the top and bottom axes to create a broken y-axis effect
        ax_bot.set_ylim(0, data_max * 1.1)
        ax_top.set_ylim(data_max * 1.05, maac_value * 1.20) # Specifying the y-limits for the top panel to show the MAAC threshold line clearly
    # New text added
        ax_top.tick_params(axis="y", labelsize=20)
        ax_top.tick_params(
            axis="x",
            which="both",
            top=False,
            bottom=False,
            labeltop=False,
            labelbottom=False,
        )

        # ax_top.axhline(
        #    y=maac_value, color="red", linestyle="--", linewidth=2,
        #    label=f"MAAC ({unit}): {maac_value:.2f}",
        #)
        #ax_top.legend(loc="upper right") # TODO: This line can probably be deleted

        maac_line = ax_top.axhline(
            y=maac_value,
            color="red",
            linestyle="--",
            linewidth=2,
            label=f"MAAC ({unit}): {maac_value:.2f}",
        )
        # TODO: Determine whether to un comment the next line
        # ax_top.legend(handles=[maac_line], loc="upper right")


        ax_top.spines["bottom"].set_visible(False) # Hides the bottom border of the top panel
        ax_bot.spines["top"].set_visible(False) # Hides the top border of the bottom panel
        ax_top.tick_params(axis="x", bottom=False, labelbottom=False) # Hides the x-axis ticks and labels for the top panel

        d = 0.5 # Sets diagonal slope of the break line in the broken y-axis. Adjust this value to change the slope of the break line
        kwargs = dict( # Define the marks' appearance for the broken y-axis
            marker=[(-1, -d), (1, d)], markersize=12, linestyle="none",
            color="k", mec="k", mew=1, clip_on=False, # clip_on=False prevents the diagonal lines from being clipped by the axes
        )
        ax_top.plot([0, 1], [0, 0], transform=ax_top.transAxes, **kwargs)
        ax_bot.plot([0, 1], [1, 1], transform=ax_bot.transAxes, **kwargs)

    # Else if a broken axis is not needed
    else:
        if maac_value is not None:
            ax_bot.axhline(
                y=maac_value, color="red", linestyle="--", linewidth=2,
                label=f"MAAC ({unit}): {maac_value:.2f}", # f"MAAC ({unit}): {maac_value:.2f}"
            )


    # Define the handles and labels for the legend, including the MAAC line if it exists
    handles, labels = ax_bot.get_legend_handles_labels()

    # If MAAC value exists
    if use_broken_axis:
        handles.append(maac_line)
        labels.append(maac_line.get_label())

    ax_bot.legend(
        handles=handles,
        labels=labels,
        loc="upper left",
        ncols= len(handles), #9,
        bbox_to_anchor=(0, -0.10),
        fancybox=True,
        fontsize=16,
    )



    ax.xaxis.set_major_locator(ticker.FixedLocator(xticks2))
    ax.xaxis.set_major_formatter(ticker.FixedFormatter(xtick_labels))
    ax.tick_params(which='major', width=0, length=0, labelsize=22, pad=8)

    # Format minor xticks - ticks between each set of bars
    ax.xaxis.set_minor_locator(ticker.FixedLocator(minor_xticks))
    ax.tick_params(which='minor', width=3, length=10, direction='inout')

    ax.set_axisbelow(True)
    ax.yaxis.grid(True, which='major', alpha=0.6, color='grey', linewidth=0.5)

    # Adjust layout to prevent legend from overlapping with x-axis label
    ax.autoscale_view()

    # Show plot in interactive window
    plt.show()

    # Save each plot to target folder; .svg file type for vector graphics ( '.pdf', '.pdf')
    fig.savefig(os.path.join(fig_dir, f"{i}.svg"), bbox_inches="tight")

    # Best fallback for older Word, python-docx, or heavy scatter plots
    fig.savefig(os.path.join(fig_dir, f"{i}.png"), bbox_inches="tight", pad_inches=0.2, dpi=300, transparent=True)


    # Explicitly close the figure to free memory
    plt.close(fig)



# %%


#%%

# Load 2016-2025 HAP_TOX emissions data
# path = os.path.abspath(r"C:\Users\378306\Py_projects\AQS_data_retrieval\data\2016_2025_HAP_TOX_Emissions.xlsx")
# emissions_df = pd.read_excel(path)


# HAPTOX_SumByYear = emissions_df.groupby(["POLLUTANT_DESC", "RPT_YEAR"], as_index=False)["SumOfTOTAL_EMIS"].sum()

# %%
