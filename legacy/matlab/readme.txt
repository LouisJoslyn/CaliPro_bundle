CaliPro: a calibration protocol for complex mathematical/computational models

by Louis Joslyn 
2019-2020


:::::::::TO INITIALLY RUN THE MODEL::::::TYPE THIS INTO THE MATLAB COMMAND WINDOW:
Calibration_Driver_pp('lhs_ode_predator_prey_settings_new_c.m')

------------------------------------
------------------------------------
Brief Overview of CaliPro:
------------------------------------
------------------------------------


 CaliPro is an automated, model-agnostic calibration
 strategy of complex systems that requires unconventional objective
 function evaluations (i.e., non-continuous objective functions) and
 utilitzes an LHS sampling scheme for sweeping global parameter space. 
 
 The steps of the calibration method are the following:
       1. Provide the Program with the Necessary Information to Run.
            - initially, this includes the model itself, the starting
              parameter ranges, any data to compare against (experimental
              data, for example) and the termination condition.
       2. Perform Sampling According to the Sampling Scheme (LHS). 
       3. Run the Model 
       4. Evaluate the Performance of the Model Against Experimental Data.
            - Create Passed Model Runs Data structure
            - Create Passed Model Runs Params Data structure
            - if performace satisfies termination condition, then leave 
              the calibration program.
       5. Perform Density (Distribution) Comparisons between Passed Model
          Parameter and Total Model Parameter Ranges.
            - Evaluate the densest portions
              of the passed parameter set ranges. 
            - The range of these densest regions are the new parameter
              ranges for the next iteration of the calibration program. 
            - AlternateRun designates if the user wishes to use the
            alternate density subtraction method of comparing passed runs vs failed runs via
            substraction of the latter from the former.  This subtraction
            gives a range of parameter values wherein the runs mostly
            passed. 
 
 Repeat this process (particularly steps 2-5) until condition is
 satisfied. As an arbitrary example, the condition might be satisfied when
 90% of individiuals have an infection where all granulomas can control the bacterial growth. 


------------------------------------
------------------------------------

....

-------------------------------------
-------------------------------------
Description of Model's Files:
inputs/outputs for these function files are listed in the header functions.  
-------------------------------------
-------------------------------------

Calibration_Driver_pp.m -------------
            Driver file for CaliPro. This is the main routine. Includes two inputs. The settings
            file name and (optionally) a runAlternate value that must be predefined to exist
            within the workspace if it is provided as an input.  In order to run CaliPro for 
            the predator prey example within Joslyn et al. 2020 (cellular and molecular bioeng.)
            the user should type the following line into the matlab command window: 
            Calibration_Driver_pp('lhs_ode_predator_prey_settings_new_c.m')
lhs_ode_predator_prey_settings_new_c.m---------
            This is a settings file for a simple predator/prey model with 2 equations and 
            4 parameters. can edit the number of samples (model runs), timepoints to analyze,
            initial parameter ranges, and specifies the model associated with those parameters.
lhs_ode_predator_prey_ode_c.m -------
            The ODEs for the predator prey model. 
lhs_ode_run_new_c.m -----------------
            function that samples parameter space using a Latin Hypercube Samplingstrategy, and
            runs the model using these parameters.  
find_hdrcde.m -----------------------
            based on the hdr function within the hdrcde package written in the R programming 
            language by Rob Hyndman, the statistician who discovered/created highest density
            region selection. Uses HDR to refine parameter space.
find_ads.m --------------------------
            function to perform alternative density subtraction to refine parameter space. 
eval_model_performance.m ------------
            function to compare the model runs against the experimental data and determine which
            of these runs "passed" (according to user specifications) and which runs "failed".
            Additionally returns the "passed" run parameters and "fail" run parameters in 
            separate parameter structures. 
plot_outcomes.m ---------------------
            plots the experimental data values, and each of the model simulations for both
            predator and prey. This was the function used to create Figure 3 in the paper.
pusheenPlot_pp.m --------------------
            function that creates the parameter density plots, which we affectionately 
            termed "Pusheen Plots".  
subplot1.m -------------------------
            function that helps with plotting formatting. based off built-in subplot function
            within matlab. 
 
--------------------------------------
--------------------------------------
Citations:
--------------------------------------
--------------------------------------
Louis R. Joslyn, Denise E. Kirschner, Jennifer J. Linderman, CaliPro: A Calibration Protocol That Utilizes Parameter Density Estimation to Explore Parameter Space and Calibrate Complex Biological Models, Cellular and Molecular Bioengineering (15 September 2020), DOI: 10.1007/s12195-020-00650-z
