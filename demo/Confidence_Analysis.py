"""Analyze model performance by confidence level.

Measures accuracy for predictions where the model has >5% confidence
(i.e., over_chance < 45% or over_chance > 55%)
"""

from pathlib import Path
import pandas as pd
import numpy as np

DEMO_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = DEMO_DIR / "validation_output"


def analyze_by_confidence():
    """Analyze performance by confidence thresholds."""
    
    # Load results
    results_path = OUTPUT_DIR / "model_validation_results.csv"
    if not results_path.exists():
        print(f"Error: {results_path} not found!")
        return
    
    df = pd.read_csv(results_path)
    
    print("=" * 80)
    print("MODEL PERFORMANCE BY CONFIDENCE LEVEL")
    print("=" * 80)
    print()
    
    # Define confidence levels
    confidence_levels = [
        (5, "Very Low (5%+)"),
        (10, "Low (10%+)"),
        (15, "Medium (15%+)"),
        (20, "High (20%+)"),
        (25, "Very High (25%+)"),
    ]
    
    results_by_confidence = []
    
    for threshold, label in confidence_levels:
        # Filter predictions with |over_chance - 50| > threshold
        # This means over_chance < (50-threshold) or over_chance > (50+threshold)
        confident = df[
            (df['over_chance'] < (50 - threshold)) | 
            (df['over_chance'] > (50 + threshold))
        ]
        
        if len(confident) == 0:
            continue
        
        total_games = len(confident)
        correct = confident['correct'].sum()
        accuracy = (correct / total_games * 100) if total_games > 0 else 0
        
        # Analyze by over vs under
        predicted_over = confident[confident['model_predicted_over']]
        predicted_under = confident[~confident['model_predicted_over']]
        
        over_correct = predicted_over['correct'].sum() if len(predicted_over) > 0 else 0
        under_correct = predicted_under['correct'].sum() if len(predicted_under) > 0 else 0
        
        over_accuracy = (over_correct / len(predicted_over) * 100) if len(predicted_over) > 0 else 0
        under_accuracy = (under_correct / len(predicted_under) * 100) if len(predicted_under) > 0 else 0
        
        results_by_confidence.append({
            "threshold": threshold,
            "label": label,
            "total_games": total_games,
            "correct": correct,
            "accuracy": accuracy,
            "over_predictions": len(predicted_over),
            "over_correct": over_correct,
            "over_accuracy": over_accuracy,
            "under_predictions": len(predicted_under),
            "under_correct": under_correct,
            "under_accuracy": under_accuracy,
        })
    
    # Print results
    print(f"{'Confidence':<20} | {'Games':<6} | {'Correct':<7} | {'Accuracy':<10} | "
          f"{'Over Acc':<10} | {'Under Acc':<10}")
    print("-" * 80)
    
    for result in results_by_confidence:
        print(f"{result['label']:<20} | {result['total_games']:<6} | "
              f"{result['correct']:<7} | {result['accuracy']:>8.1f}% | "
              f"{result['over_accuracy']:>8.1f}% | {result['under_accuracy']:>8.1f}%")
    
    print()
    print("=" * 80)
    print("DETAILED BREAKDOWN BY CONFIDENCE LEVEL")
    print("=" * 80)
    
    for result in results_by_confidence:
        print()
        print(f"🎯 {result['label']}")
        print("-" * 80)
        print(f"  Total Predictions:        {result['total_games']:>6} games")
        print(f"  Correct Predictions:      {result['correct']:>6} games")
        print(f"  Overall Accuracy:         {result['accuracy']:>6.1f}%")
        print()
        print(f"  Predicted OVER:           {result['over_predictions']:>6} games")
        print(f"    Correct:                {result['over_correct']:>6} games")
        print(f"    Accuracy:               {result['over_accuracy']:>6.1f}%")
        print()
        print(f"  Predicted UNDER:          {result['under_predictions']:>6} games")
        print(f"    Correct:                {result['under_correct']:>6} games")
        print(f"    Accuracy:               {result['under_accuracy']:>6.1f}%")
    
    # Overall comparison
    print()
    print("=" * 80)
    print("OVERALL COMPARISON")
    print("=" * 80)
    
    all_games = len(df)
    all_correct = df['correct'].sum()
    all_accuracy = (all_correct / all_games * 100)
    
    print(f"All Predictions (confidence 0%+):     {all_games:>6} games | "
          f"{all_correct:>6} correct | {all_accuracy:>6.1f}% accuracy")
    
    if results_by_confidence:
        high_conf = results_by_confidence[0]  # 5%+ confidence
        print(f"High Confidence Only (5%+):           {high_conf['total_games']:>6} games | "
              f"{high_conf['correct']:>6} correct | {high_conf['accuracy']:>6.1f}% accuracy")
        
        # Calculate improvement
        improvement = high_conf['accuracy'] - all_accuracy
        pct_of_games = (high_conf['total_games'] / all_games * 100)
        
        print()
        print(f"  Improvement with high confidence:   {improvement:>+6.1f}pp")
        print(f"  Games with >5% confidence:          {pct_of_games:>6.1f}% of total")
    
    # Save to CSV
    print()
    print("=" * 80)
    
    if results_by_confidence:
        output_df = pd.DataFrame(results_by_confidence)
        output_path = OUTPUT_DIR / "confidence_analysis.csv"
        output_df.to_csv(output_path, index=False)
        print(f"✓ Detailed results saved to: {output_path}")
    
    # Detailed per-player analysis for 5%+ confidence
    print()
    print("=" * 80)
    print("TOP PLAYERS BY CONFIDENCE ACCURACY (5%+ CONFIDENCE ONLY)")
    print("=" * 80)
    
    confident_df = df[
        (df['over_chance'] < 45) | (df['over_chance'] > 55)
    ]
    
    if len(confident_df) > 0:
        player_analysis = confident_df.groupby('player').agg({
            'correct': ['sum', 'count', 'mean']
        }).reset_index()
        
        player_analysis.columns = ['player', 'correct_count', 'total_games', 'accuracy']
        player_analysis = player_analysis[player_analysis['total_games'] >= 3]  # At least 3 games
        player_analysis = player_analysis.sort_values('accuracy', ascending=False)
        
        print()
        print(f"{'Player':<25} | {'Confidence Games':<16} | {'Correct':<7} | {'Accuracy':<10}")
        print("-" * 80)
        
        for idx, row in player_analysis.head(15).iterrows():
            print(f"{row['player']:<25} | {int(row['total_games']):<16} | "
                  f"{int(row['correct_count']):<7} | {row['accuracy']*100:>8.1f}%")
        
        print()
        print("WORST PERFORMERS BY CONFIDENCE ACCURACY (5%+ CONFIDENCE ONLY)")
        print("-" * 80)
        
        for idx, row in player_analysis.tail(10).iterrows():
            print(f"{row['player']:<25} | {int(row['total_games']):<16} | "
                  f"{int(row['correct_count']):<7} | {row['accuracy']*100:>8.1f}%")
    
    print()
    print("=" * 80)


if __name__ == "__main__":
    analyze_by_confidence()
